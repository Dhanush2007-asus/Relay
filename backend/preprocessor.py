"""Data preprocessing pipeline: anonymization, cleaning, sessionization, and NLP feedback classification."""

from __future__ import annotations

import hashlib
import hmac
import re
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from backend.config import ANONYMIZATION_SALT, SESSION_TIMEOUT_MINUTES

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")

_NOISE_EVENT_TYPES = {"heartbeat_ping", "telemetry_keepalive"}
_BOT_DEVICES = {"bot_crawler", "headless_monitor"}

FEEDBACK_THEME_MAP = {
    "Unclear Product Info": "Product Specs & Sizing",
    "Delivery Uncertainty": "Shipping & Delivery",
    "Payment Failure": "Payment & Gateway",
    "Poor Recommendations": "Recommendation Relevance",
    "Post-Purchase Concern": "Order & Return Anxiety",
    "Healthy Journey": "Positive Experience",
}

_NLP_TRAINING_SEEDS: List[Tuple[str, str]] = [
    ("sizing chart missing unclear dimensions compatibility specs details", "Product Specs & Sizing"),
    ("material description confusing measurements do not match fit unsure", "Product Specs & Sizing"),
    ("is this compatible with usb-c laptop ports missing technical specs", "Product Specs & Sizing"),
    ("shipping fee appeared checkout delivery takes days no guaranteed date", "Shipping & Delivery"),
    ("unexpected shipping surcharge vague eta window express delivery missing", "Shipping & Delivery"),
    ("delivery estimate unclear shipping cost too high at checkout", "Shipping & Delivery"),
    ("payment failed gateway timeout 3ds authentication card declined error", "Payment & Gateway"),
    ("upi bank timeout retry failed checkout payment keeps rejecting", "Payment & Gateway"),
    ("card works fine elsewhere payment step error send alternative link", "Payment & Gateway"),
    ("recommended items out of stock irrelevant accessories wrong price range", "Recommendation Relevance"),
    ("recommendations unrelated suggested sizes unavailable search irrelevant", "Recommendation Relevance"),
    ("frequently bought together makes no sense out of stock variant", "Recommendation Relevance"),
    ("order stuck delayed at hub no tracking update return portal error", "Order & Return Anxiety"),
    ("carrier exception package delayed days refund status support ticket", "Order & Return Anxiety"),
    ("where is my order tracking frozen return label broken", "Order & Return Anxiety"),
    ("smooth checkout fast delivery specs matched accurately love it", "Positive Experience"),
    ("great product arrived on time easy payment experience", "Positive Experience"),
    ("accurate sizing quick shipping hassle free purchase", "Positive Experience"),
]


def anonymize_identifier(raw_id: str, salt: str = ANONYMIZATION_SALT) -> str:
    """Deterministically pseudonymize a customer identifier via HMAC-SHA256."""
    digest = hmac.new(salt.encode("utf-8"), raw_id.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"ANON-{digest[:10].upper()}"


def redact_pii_text(text: str) -> Tuple[str, int]:
    """Redact emails and phone numbers in free-text feedback/transcripts."""
    redactions = 0
    cleaned, n_emails = _EMAIL_RE.subn("[REDACTED_EMAIL]", text)
    redactions += n_emails
    cleaned, n_phones = _PHONE_RE.subn("[REDACTED_PHONE]", cleaned)
    redactions += n_phones
    return cleaned, redactions


class FeedbackThemeClassifier:
    """TF-IDF + LogisticRegression classifier for feedback themes and sentiment."""

    def __init__(self) -> None:
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        texts = [t for t, _ in _NLP_TRAINING_SEEDS]
        labels = [lbl for _, lbl in _NLP_TRAINING_SEEDS]
        X = self.vectorizer.fit_transform(texts)
        self.model = LogisticRegression(max_iter=500, random_state=42)
        self.model.fit(X, labels)

    def classify(self, text: str, rating: Optional[int] = None) -> Dict[str, Any]:
        X = self.vectorizer.transform([text])
        probs = self.model.predict_proba(X)[0]
        classes = self.model.classes_
        best_idx = int(probs.argmax())
        theme = str(classes[best_idx])
        confidence = float(probs[best_idx])

        # Compute sentiment (-1.0 to +1.0) combining rating and positive-theme probability
        pos_idx = list(classes).index("Positive Experience") if "Positive Experience" in classes else -1
        pos_prob = float(probs[pos_idx]) if pos_idx >= 0 else 0.0
        if rating is not None:
            rating_norm = (rating - 3.0) / 2.0  # 1 -> -1.0, 5 -> +1.0
            sentiment = round(0.65 * rating_norm + 0.35 * (2.0 * pos_prob - 1.0), 3)
        else:
            sentiment = round(2.0 * pos_prob - 1.0, 3)

        return {
            "theme": theme,
            "confidence": round(confidence, 3),
            "sentiment_score": sentiment,
        }


def _parse_ts(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00"))


def clean_events(raw_events: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Anonymize PII, filter bot/noise pings, sort chronologically, and deduplicate double-clicks."""
    stats = {
        "raw_event_count": len(raw_events),
        "noise_events_removed": 0,
        "duplicates_removed": 0,
        "pii_fields_stripped": 0,
    }

    filtered: List[Dict[str, Any]] = []
    for ev in raw_events:
        if ev.get("event_type") in _NOISE_EVENT_TYPES or ev.get("device") in _BOT_DEVICES:
            stats["noise_events_removed"] += 1
            continue

        raw_cid = str(ev.get("raw_customer_id", "UNKNOWN"))
        anon_cid = anonymize_identifier(raw_cid)

        cleaned_ev = {
            k: v
            for k, v in ev.items()
            if k not in {"raw_customer_id", "customer_email", "customer_phone", "customer_name"}
        }
        stripped_here = sum(
            1 for k in ("raw_customer_id", "customer_email", "customer_phone", "customer_name") if k in ev
        )
        stats["pii_fields_stripped"] += stripped_here

        cleaned_ev["anon_customer_id"] = anon_cid
        cleaned_ev["_raw_customer_id_ref"] = raw_cid  # Internal only for joining synthetic truth in eval
        cleaned_ev["_dt"] = _parse_ts(str(ev["timestamp"]))
        filtered.append(cleaned_ev)

    # Sort by customer and timestamp
    filtered.sort(key=lambda e: (e["anon_customer_id"], e["_dt"]))

    # Deduplicate consecutive identical (event_type, page) within 3 seconds
    deduped: List[Dict[str, Any]] = []
    last_by_cust: Dict[str, Dict[str, Any]] = {}
    for ev in filtered:
        cid = ev["anon_customer_id"]
        prev = last_by_cust.get(cid)
        if (
            prev is not None
            and prev["event_type"] == ev["event_type"]
            and prev["page"] == ev["page"]
            and (ev["_dt"] - prev["_dt"]) <= timedelta(seconds=3)
        ):
            stats["duplicates_removed"] += 1
            continue
        last_by_cust[cid] = ev
        deduped.append(ev)

    stats["cleaned_event_count"] = len(deduped)
    return deduped, stats


def sessionize_and_enrich(
    raw_dataset: Dict[str, Any],
    classifier: Optional[FeedbackThemeClassifier] = None,
) -> Dict[str, Any]:
    """Run full preprocessing pipeline across clickstream, payments, feedback, orders, and products."""
    if classifier is None:
        classifier = FeedbackThemeClassifier()

    products_by_id = {p["product_id"]: p for p in raw_dataset.get("products", [])}
    cleaned_events, event_stats = clean_events(raw_dataset.get("events", []))

    # Group by anonymized customer and split into sessions using 30-minute inactivity timeout
    events_by_cust: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ev in cleaned_events:
        events_by_cust[ev["anon_customer_id"]].append(ev)

    # Anonymize & classify feedback
    pii_redactions = 0
    feedback_by_cust: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for fb in raw_dataset.get("feedback_items", []):
        anon_cid = anonymize_identifier(str(fb.get("raw_customer_id", "UNKNOWN")))
        redacted_text, red_count = redact_pii_text(str(fb.get("text", "")))
        pii_redactions += red_count
        nlp_result = classifier.classify(redacted_text, fb.get("rating"))
        feedback_by_cust[anon_cid].append({
            "feedback_id": fb.get("feedback_id"),
            "source": fb.get("source"),
            "anon_customer_id": anon_cid,
            "product_id": fb.get("product_id"),
            "created_at": fb.get("created_at"),
            "rating": fb.get("rating"),
            "text": redacted_text,
            "theme": nlp_result["theme"],
            "theme_confidence": nlp_result["confidence"],
            "sentiment_score": nlp_result["sentiment_score"],
        })

    # Anonymize payments & orders
    payments_by_cust: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in raw_dataset.get("payment_logs", []):
        anon_cid = anonymize_identifier(str(p.get("raw_customer_id", "UNKNOWN")))
        clean_p = {k: v for k, v in p.items() if k != "raw_customer_id"}
        clean_p["anon_customer_id"] = anon_cid
        payments_by_cust[anon_cid].append(clean_p)

    orders_by_cust: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for o in raw_dataset.get("orders", []):
        anon_cid = anonymize_identifier(str(o.get("raw_customer_id", "UNKNOWN")))
        clean_o = {k: v for k, v in o.items() if k != "raw_customer_id"}
        clean_o["anon_customer_id"] = anon_cid
        orders_by_cust[anon_cid].append(clean_o)

    truth_by_anon: Dict[str, str] = {}
    for raw_cid, truth in raw_dataset.get("ground_truth_by_customer", {}).items():
        truth_by_anon[anonymize_identifier(raw_cid)] = truth

    # Build structured session records
    sessions: List[Dict[str, Any]] = []
    sess_counter = 0
    timeout = timedelta(minutes=SESSION_TIMEOUT_MINUTES)

    for anon_cid, cust_events in events_by_cust.items():
        chunks: List[List[Dict[str, Any]]] = []
        current_chunk: List[Dict[str, Any]] = []
        for ev in cust_events:
            if current_chunk and (ev["_dt"] - current_chunk[-1]["_dt"]) > timeout:
                chunks.append(current_chunk)
                current_chunk = [ev]
            else:
                current_chunk.append(ev)
        if current_chunk:
            chunks.append(current_chunk)

        cust_payments = payments_by_cust.get(anon_cid, [])
        cust_feedback = feedback_by_cust.get(anon_cid, [])
        cust_orders = orders_by_cust.get(anon_cid, [])

        for chunk_idx, chunk in enumerate(chunks):
            sess_counter += 1
            sess_id = f"SESS-{sess_counter:04d}"
            start_dt = chunk[0]["_dt"]
            end_dt = chunk[-1]["_dt"]
            duration_sec = max(1, int((end_dt - start_dt).total_seconds()))

            event_types = [e["event_type"] for e in chunk]
            is_post_purchase_session = any(
                et in {"order_tracking_view", "return_policy_view", "support_chat_open"}
                for et in event_types
            )

            # Determine primary product
            primary_pid = next((e.get("product_id") for e in chunk if e.get("product_id")), "SKU-101")
            product = products_by_id.get(primary_pid, {})

            # Filter payment logs belonging to this session window (or customer if single session)
            session_payments = [
                p for p in cust_payments
                if (start_dt - timedelta(minutes=5)) <= _parse_ts(p["timestamp"]) <= (end_dt + timedelta(minutes=5))
            ]

            # Attach orders & feedback to post-purchase or final session of customer
            is_last_chunk = chunk_idx == len(chunks) - 1
            session_orders = cust_orders if (is_post_purchase_session or len(chunks) == 1) else []
            session_feedback = cust_feedback if is_last_chunk else []

            # Clean internal _dt before returning
            public_events = []
            for e in chunk:
                pe = {k: v for k, v in e.items() if k not in {"_dt", "_raw_customer_id_ref"}}
                public_events.append(pe)

            # Ground truth label for evaluation metrics (if customer had multiple chunks, chunk 0 on post-purchase converted cleanly)
            raw_truth = truth_by_anon.get(anon_cid, "Healthy Journey")
            if raw_truth == "Post-Purchase Concern" and not is_post_purchase_session and len(chunks) > 1:
                effective_truth = "Healthy Journey"
            else:
                effective_truth = raw_truth

            sessions.append({
                "session_id": sess_id,
                "anon_customer_id": anon_cid,
                "segment": chunk[0].get("segment", "Returning"),
                "device": chunk[0].get("device", "desktop"),
                "referrer": chunk[0].get("referrer", "direct"),
                "start_time": start_dt.isoformat(),
                "end_time": end_dt.isoformat(),
                "duration_sec": duration_sec,
                "product_id": primary_pid,
                "product": product,
                "events": public_events,
                "payment_logs": session_payments,
                "feedback": session_feedback,
                "orders": session_orders,
                "is_post_purchase": is_post_purchase_session,
                "converted": "order_confirmed" in event_types,
                "ground_truth_friction": effective_truth,
            })

    # Sort newest sessions first for operator workflow
    sessions.sort(key=lambda s: s["start_time"], reverse=True)

    preprocessing_summary = {
        **event_stats,
        "pii_text_redactions": pii_redactions,
        "feedback_classified": sum(len(v) for v in feedback_by_cust.values()),
        "sessions_created": len(sessions),
        "anonymization_method": "HMAC-SHA256 + Regex PII Redaction",
        "session_timeout_minutes": SESSION_TIMEOUT_MINUTES,
    }

    return {
        "sessions": sessions,
        "preprocessing_summary": preprocessing_summary,
        "products": raw_dataset.get("products", []),
    }
