"""ML prediction engine for journey risk scoring, friction classification, and signal attribution."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

from backend.config import FRICTION_CATEGORIES, FRICTION_METADATA

FEATURE_NAMES = [
    "spec_tab_clicks",
    "product_compares",
    "size_compat_checks",
    "qa_views",
    "cart_removals",
    "shipping_checks",
    "promo_failures",
    "checkout_abandoned_flag",
    "payment_failures",
    "payment_max_latency_ms",
    "recommendation_clicks",
    "quick_bounces",
    "out_of_stock_hits",
    "order_tracking_views",
    "return_policy_views",
    "support_chat_opens",
    "product_spec_completeness",
    "product_has_size_guide",
    "product_delivery_sla_days",
    "product_shipping_fee",
    "product_return_rate",
    "order_delay_days",
    "feedback_sentiment",
    "theme_product_info",
    "theme_shipping",
    "theme_payment",
    "theme_recommendations",
    "theme_post_purchase",
]

FEATURE_LABELS = {
    "spec_tab_clicks": "Repeated spec-tab clicks",
    "product_compares": "Product comparison loops",
    "size_compat_checks": "Size/compatibility checks",
    "qa_views": "Q&A section lookups",
    "cart_removals": "Cart item removals",
    "shipping_checks": "Shipping estimator & policy views",
    "promo_failures": "Failed promo code attempts",
    "checkout_abandoned_flag": "Checkout abandonment event",
    "payment_failures": "Payment gateway failure count",
    "payment_max_latency_ms": "Payment gateway latency (ms)",
    "recommendation_clicks": "Recommendation widget clicks",
    "quick_bounces": "Quick bounce (<10s dwell)",
    "out_of_stock_hits": "Out-of-stock variant hits",
    "order_tracking_views": "Repeated order tracking views",
    "return_policy_views": "Return policy lookups",
    "support_chat_opens": "Support chat escalations",
    "product_spec_completeness": "Product spec completeness",
    "product_has_size_guide": "Size guide availability",
    "product_delivery_sla_days": "Promised delivery SLA (days)",
    "product_shipping_fee": "Checkout shipping fee ($)",
    "product_return_rate": "SKU historical return rate",
    "order_delay_days": "Carrier delay beyond SLA (days)",
    "feedback_sentiment": "Customer feedback sentiment",
    "theme_product_info": "NLP theme: Product Specs & Sizing",
    "theme_shipping": "NLP theme: Shipping & Delivery",
    "theme_payment": "NLP theme: Payment & Gateway",
    "theme_recommendations": "NLP theme: Recommendation Relevance",
    "theme_post_purchase": "NLP theme: Order & Return Anxiety",
}


def extract_session_features(session: Dict[str, Any]) -> Dict[str, float]:
    """Engineer a deterministic feature dictionary from one preprocessed session."""
    events = session.get("events", [])
    event_types = [e.get("event_type", "") for e in events]
    product = session.get("product", {})
    payments = session.get("payment_logs", [])
    feedback = session.get("feedback", [])
    orders = session.get("orders", [])

    failed_payments = [p for p in payments if p.get("status") == "FAILED"]
    max_latency = max((float(p.get("gateway_latency_ms", 0)) for p in payments), default=0.0)

    promo_failures = sum(
        1 for e in events
        if e.get("event_type") == "promo_code_attempt" and "INVALID" in str(e.get("promo_status", ""))
    )

    max_delay = max((float(o.get("actual_delay_days", 0)) for o in orders), default=0.0)
    avg_sentiment = (
        float(np.mean([float(f.get("sentiment_score", 0.0)) for f in feedback]))
        if feedback
        else 0.0
    )
    themes = {f.get("theme", "") for f in feedback}

    return {
        "spec_tab_clicks": float(event_types.count("spec_tab_click")),
        "product_compares": float(event_types.count("product_compare")),
        "size_compat_checks": float(event_types.count("size_or_compat_check")),
        "qa_views": float(event_types.count("qa_section_view")),
        "cart_removals": float(event_types.count("remove_from_cart")),
        "shipping_checks": float(
            event_types.count("shipping_estimator_check")
            + event_types.count("shipping_policy_view")
            + event_types.count("shipping_step_view")
        ),
        "promo_failures": float(promo_failures),
        "checkout_abandoned_flag": 1.0 if "checkout_abandoned" in event_types else 0.0,
        "payment_failures": float(len(failed_payments)),
        "payment_max_latency_ms": max_latency,
        "recommendation_clicks": float(event_types.count("recommendation_click")),
        "quick_bounces": float(event_types.count("quick_bounce")),
        "out_of_stock_hits": float(event_types.count("variant_out_of_stock")),
        "order_tracking_views": float(event_types.count("order_tracking_view")),
        "return_policy_views": float(event_types.count("return_policy_view")),
        "support_chat_opens": float(event_types.count("support_chat_open")),
        "product_spec_completeness": float(product.get("spec_completeness", 0.85)),
        "product_has_size_guide": 1.0 if product.get("has_size_guide", True) else 0.0,
        "product_delivery_sla_days": float(product.get("delivery_sla_days", 3)),
        "product_shipping_fee": float(product.get("shipping_fee", 0.0)),
        "product_return_rate": float(product.get("return_rate", 0.08)),
        "order_delay_days": max_delay,
        "feedback_sentiment": avg_sentiment,
        "theme_product_info": 1.0 if "Product Specs & Sizing" in themes else 0.0,
        "theme_shipping": 1.0 if "Shipping & Delivery" in themes else 0.0,
        "theme_payment": 1.0 if "Payment & Gateway" in themes else 0.0,
        "theme_recommendations": 1.0 if "Recommendation Relevance" in themes else 0.0,
        "theme_post_purchase": 1.0 if "Order & Return Anxiety" in themes else 0.0,
    }


def _vectorize(feat_dict: Dict[str, float]) -> np.ndarray:
    return np.array([feat_dict[name] for name in FEATURE_NAMES], dtype=float)


class JourneyMLEngine:
    """Trains and serves risk prediction + friction category classification models."""

    def __init__(self) -> None:
        self.risk_model = GradientBoostingClassifier(
            n_estimators=90, max_depth=3, learning_rate=0.08, random_state=42
        )
        self.friction_model = RandomForestClassifier(
            n_estimators=140, max_depth=8, random_state=42
        )
        self.feature_means: np.ndarray = np.zeros(len(FEATURE_NAMES))
        self.feature_stds: np.ndarray = np.ones(len(FEATURE_NAMES))
        self.eval_metrics: Dict[str, Any] = {}
        self.is_trained = False

    def fit(self, sessions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Fit models on preprocessed sessions and compute held-out validation metrics."""
        X_rows = []
        y_friction = []
        y_risk = []

        for s in sessions:
            feats = extract_session_features(s)
            X_rows.append(_vectorize(feats))
            label = s.get("ground_truth_friction", "Healthy Journey")
            y_friction.append(label)
            y_risk.append(0 if label == "Healthy Journey" else 1)

        X = np.vstack(X_rows)
        y_fric_arr = np.array(y_friction)
        y_risk_arr = np.array(y_risk)

        self.feature_means = X.mean(axis=0)
        self.feature_stds = np.where(X.std(axis=0) > 1e-6, X.std(axis=0), 1.0)

        # Stratified train/test evaluation for honest metrics
        X_tr, X_te, yf_tr, yf_te, yr_tr, yr_te = train_test_split(
            X, y_fric_arr, y_risk_arr, test_size=0.25, random_state=42, stratify=y_fric_arr
        )
        eval_fric = RandomForestClassifier(n_estimators=140, max_depth=8, random_state=42)
        eval_risk = GradientBoostingClassifier(
            n_estimators=90, max_depth=3, learning_rate=0.08, random_state=42
        )
        eval_fric.fit(X_tr, yf_tr)
        eval_risk.fit(X_tr, yr_tr)

        pf = eval_fric.predict(X_te)
        pr = eval_risk.predict(X_te)

        # Now fit production models on full training corpus
        self.friction_model.fit(X, y_fric_arr)
        self.risk_model.fit(X, y_risk_arr)
        self.is_trained = True

        self.eval_metrics = {
            "train_samples": int(len(X_tr)),
            "test_samples": int(len(X_te)),
            "friction_accuracy": round(float(accuracy_score(yf_te, pf)), 4),
            "friction_macro_f1": round(float(f1_score(yf_te, pf, average="macro")), 4),
            "risk_accuracy": round(float(accuracy_score(yr_te, pr)), 4),
            "top_global_features": self.get_global_feature_importance(top_k=8),
        }
        return self.eval_metrics

    def get_global_feature_importance(self, top_k: int = 8) -> List[Dict[str, Any]]:
        if not self.is_trained:
            return []
        importances = self.friction_model.feature_importances_
        pairs = sorted(
            zip(FEATURE_NAMES, importances),
            key=lambda x: x[1],
            reverse=True,
        )[:top_k]
        return [
            {
                "feature": name,
                "label": FEATURE_LABELS.get(name, name),
                "importance": round(float(val), 4),
            }
            for name, val in pairs
        ]

    def predict_session(self, session: Dict[str, Any]) -> Dict[str, Any]:
        """Score a single session for abandonment risk, friction class, and local feature drivers."""
        feats = extract_session_features(session)
        x = _vectorize(feats).reshape(1, -1)

        risk_probs = self.risk_model.predict_proba(x)[0]
        # Class 1 = at risk
        risk_idx = list(self.risk_model.classes_).index(1) if 1 in self.risk_model.classes_ else 0
        risk_prob = float(risk_probs[risk_idx])

        fric_probs = self.friction_model.predict_proba(x)[0]
        fric_classes = list(self.friction_model.classes_)
        best_idx = int(np.argmax(fric_probs))
        predicted_friction = str(fric_classes[best_idx])
        friction_confidence = float(fric_probs[best_idx])

        # Blend risk score cleanly so healthy journeys stay low and severe friction rises toward 95+
        healthy_prob = (
            float(fric_probs[fric_classes.index("Healthy Journey")])
            if "Healthy Journey" in fric_classes
            else 0.0
        )
        raw_risk_score = 100.0 * (0.6 * risk_prob + 0.4 * (1.0 - healthy_prob))
        risk_score = int(round(max(2.0, min(99.0, raw_risk_score))))

        if risk_score >= 80:
            risk_tier = "Critical"
        elif risk_score >= 60:
            risk_tier = "High"
        elif risk_score >= 35:
            risk_tier = "Medium"
        else:
            risk_tier = "Low"

        # Compute revenue at risk & expected recovery lift
        product_price = float(session.get("product", {}).get("price", 0.0))
        shipping_fee = float(session.get("product", {}).get("shipping_fee", 0.0))
        order_val = sum(float(o.get("order_total", 0.0)) for o in session.get("orders", []))
        cart_or_order_value = order_val if order_val > 0 else (product_price + shipping_fee)
        revenue_at_risk = round(cart_or_order_value * (risk_score / 100.0), 2) if predicted_friction != "Healthy Journey" else 0.0

        meta = FRICTION_METADATA.get(predicted_friction, FRICTION_METADATA["Healthy Journey"])
        expected_lift = round(meta["avg_recovery_lift"] * (0.7 + 0.3 * friction_confidence), 2)

        # Local feature attribution using z-score deviation weighted by model importance
        importances = self.friction_model.feature_importances_
        z_scores = (x[0] - self.feature_means) / self.feature_stds
        # For protective features (spec_completeness, has_size_guide, sentiment), lower values drive risk
        protective = {"product_spec_completeness", "product_has_size_guide", "feedback_sentiment"}
        contributions = []
        for idx_f, fname in enumerate(FEATURE_NAMES):
            direction = -z_scores[idx_f] if fname in protective else z_scores[idx_f]
            if direction > 0.25 and importances[idx_f] > 0.005:
                impact = float(direction * importances[idx_f])
                contributions.append({
                    "feature": fname,
                    "label": FEATURE_LABELS.get(fname, fname),
                    "value": round(float(feats[fname]), 2),
                    "impact_score": round(impact, 4),
                })

        contributions.sort(key=lambda c: c["impact_score"], reverse=True)
        top_drivers = contributions[:5]

        # Normalize driver percentages for crisp UI bar charts
        total_imp = sum(d["impact_score"] for d in top_drivers) or 1.0
        for d in top_drivers:
            d["share_pct"] = round(100.0 * d["impact_score"] / total_imp, 1)

        class_distribution = {
            str(cls): round(float(prob), 3)
            for cls, prob in sorted(zip(fric_classes, fric_probs), key=lambda p: p[1], reverse=True)
        }

        return {
            "risk_score": risk_score,
            "risk_tier": risk_tier,
            "predicted_friction": predicted_friction,
            "friction_confidence": round(friction_confidence, 3),
            "owning_team": meta["owning_team"],
            "secondary_team": meta["secondary_team"],
            "revenue_at_risk": revenue_at_risk,
            "expected_recovery_lift": expected_lift,
            "features": feats,
            "top_drivers": top_drivers,
            "class_probabilities": class_distribution,
        }
