"""Central orchestration store uniting preprocessing, ML, reasoning, recovery, and workflows."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.config import FRICTION_CATEGORIES, FRICTION_METADATA
from backend.data_generator import PRODUCTS, generate_initial_dataset, generate_scenario_bundle
from backend.ml_engine import JourneyMLEngine
from backend.preprocessor import FeedbackThemeClassifier, sessionize_and_enrich
from backend.reasoning_engine import build_causal_explanation
from backend.recovery_assistant import generate_assisted_responses
from backend.workflow_engine import WorkflowEngine


class JourneyIntelligenceStore:
    """In-memory orchestrator holding raw data, analyzed sessions, ML models, and workflows."""

    def __init__(self, num_journeys: int = 140, seed: int = 42) -> None:
        self._rng = random.Random(seed + 100)
        self._sim_counter = 5000
        self.nlp_classifier = FeedbackThemeClassifier()
        self.ml_engine = JourneyMLEngine()
        self.workflow_engine = WorkflowEngine()

        self.raw_dataset = generate_initial_dataset(num_journeys=num_journeys, seed=seed)
        processed = sessionize_and_enrich(self.raw_dataset, classifier=self.nlp_classifier)
        self.preprocessing_summary = processed["preprocessing_summary"]
        self.products = processed["products"]

        self.ml_metrics = self.ml_engine.fit(processed["sessions"])

        self.analyzed_sessions: List[Dict[str, Any]] = []
        self._sessions_by_id: Dict[str, Dict[str, Any]] = {}

        for idx, sess in enumerate(processed["sessions"]):
            analyzed = self._analyze_single_session(sess, auto_trigger=(idx < 25))
            self.analyzed_sessions.append(analyzed)
            self._sessions_by_id[analyzed["session_id"]] = analyzed

    def _analyze_single_session(self, sess: Dict[str, Any], auto_trigger: bool = False) -> Dict[str, Any]:
        prediction = self.ml_engine.predict_session(sess)
        reasoning = build_causal_explanation(sess, prediction)
        assisted_responses = generate_assisted_responses(sess, prediction, reasoning)

        analyzed = {
            **sess,
            "prediction": prediction,
            "reasoning": reasoning,
            "assisted_responses": assisted_responses,
            "triggered_workflows": [],
        }
        self.workflow_engine.evaluate_session(analyzed, auto_execute=auto_trigger)
        return analyzed

    def get_overview(self) -> Dict[str, Any]:
        """Compute executive KPIs, funnel drop-off + root-cause analytics, and team/product rollups."""
        total = len(self.analyzed_sessions)
        at_risk = [s for s in self.analyzed_sessions if s["prediction"]["predicted_friction"] != "Healthy Journey"]
        critical_high = [s for s in self.analyzed_sessions if s["prediction"]["risk_tier"] in ("Critical", "High")]

        total_rev_at_risk = round(sum(s["prediction"]["revenue_at_risk"] for s in at_risk), 2)
        projected_recovery = round(
            sum(s["prediction"]["revenue_at_risk"] * s["prediction"]["expected_recovery_lift"] for s in at_risk),
            2,
        )
        avg_risk = round(
            sum(s["prediction"]["risk_score"] for s in self.analyzed_sessions) / max(1, total),
            1,
        )

        # Friction breakdown
        fric_counts = Counter(s["prediction"]["predicted_friction"] for s in self.analyzed_sessions)
        fric_rev = defaultdict(float)
        for s in self.analyzed_sessions:
            fric_rev[s["prediction"]["predicted_friction"]] += s["prediction"]["revenue_at_risk"]

        friction_breakdown = []
        for cat in FRICTION_CATEGORIES:
            meta = FRICTION_METADATA[cat]
            cnt = fric_counts.get(cat, 0)
            friction_breakdown.append({
                "category": cat,
                "short_label": meta["short_label"],
                "count": cnt,
                "share_pct": round(100.0 * cnt / max(1, total), 1),
                "revenue_at_risk": round(fric_rev[cat], 2),
                "owning_team": meta["owning_team"],
                "color": meta["color"],
                "description": meta["description"],
            })

        # Team workload & impact breakdown
        team_map: Dict[str, Dict[str, Any]] = {}
        for s in at_risk:
            team = s["prediction"]["owning_team"]
            if team == "None":
                continue
            entry = team_map.setdefault(team, {
                "team": team,
                "open_friction_sessions": 0,
                "critical_count": 0,
                "revenue_at_risk": 0.0,
                "top_friction": Counter(),
            })
            entry["open_friction_sessions"] += 1
            if s["prediction"]["risk_tier"] == "Critical":
                entry["critical_count"] += 1
            entry["revenue_at_risk"] += s["prediction"]["revenue_at_risk"]
            entry["top_friction"][s["prediction"]["predicted_friction"]] += 1

        team_breakdown = []
        for t in team_map.values():
            top_f = t["top_friction"].most_common(1)[0][0]
            team_breakdown.append({
                "team": t["team"],
                "open_friction_sessions": t["open_friction_sessions"],
                "critical_count": t["critical_count"],
                "revenue_at_risk": round(t["revenue_at_risk"], 2),
                "primary_friction": top_f,
            })
        team_breakdown.sort(key=lambda x: x["revenue_at_risk"], reverse=True)

        # Journey funnel stages with WHY (top friction cause at each drop-off stage)
        pre_purchase = [s for s in self.analyzed_sessions if not s["is_post_purchase"]]
        n_discovery = len(pre_purchase)
        n_cart = sum(1 for s in pre_purchase if any(e["event_type"] == "add_to_cart" for e in s["events"]))
        n_checkout = sum(1 for s in pre_purchase if any(e["event_type"] == "checkout_start" for e in s["events"]))
        n_payment = sum(1 for s in pre_purchase if any(e["event_type"] == "payment_attempt" for e in s["events"]))
        n_converted = sum(1 for s in pre_purchase if s["converted"])

        funnel_stages = [
            {
                "stage": "Discovery & PDP",
                "sessions": n_discovery,
                "drop_offs": max(0, n_discovery - n_cart),
                "primary_cause": "Unclear Product Info & Poor Recommendations",
                "owning_team": "Product / Marketing",
            },
            {
                "stage": "Add to Cart",
                "sessions": n_cart,
                "drop_offs": max(0, n_cart - n_checkout),
                "primary_cause": "Shipping Cost Shock & Spec Uncertainty",
                "owning_team": "Operations / Product",
            },
            {
                "stage": "Checkout & Shipping",
                "sessions": n_checkout,
                "drop_offs": max(0, n_checkout - n_payment),
                "primary_cause": "Delivery Uncertainty & Missing Express ETA",
                "owning_team": "Operations",
            },
            {
                "stage": "Payment Attempt",
                "sessions": n_payment,
                "drop_offs": max(0, n_payment - n_converted),
                "primary_cause": "Gateway Timeout, 3DS & Card Declines",
                "owning_team": "Payments",
            },
            {
                "stage": "Order Completed",
                "sessions": n_converted,
                "drop_offs": sum(1 for s in self.analyzed_sessions if s["prediction"]["predicted_friction"] == "Post-Purchase Concern"),
                "primary_cause": "Carrier Hub Delays & Return Anxiety (Post-Purchase)",
                "owning_team": "Customer Service",
            },
        ]

        # Product friction hotspots
        prod_stats: Dict[str, Dict[str, Any]] = {}
        for p in self.products:
            prod_stats[p["product_id"]] = {
                **p,
                "sessions": 0,
                "friction_sessions": 0,
                "revenue_at_risk": 0.0,
                "top_issue_counter": Counter(),
            }
        for s in self.analyzed_sessions:
            pid = s["product_id"]
            if pid not in prod_stats:
                continue
            prod_stats[pid]["sessions"] += 1
            if s["prediction"]["predicted_friction"] != "Healthy Journey":
                prod_stats[pid]["friction_sessions"] += 1
                prod_stats[pid]["revenue_at_risk"] += s["prediction"]["revenue_at_risk"]
                prod_stats[pid]["top_issue_counter"][s["prediction"]["predicted_friction"]] += 1

        product_hotspots = []
        for ps in prod_stats.values():
            top_issue = ps["top_issue_counter"].most_common(1)[0][0] if ps["top_issue_counter"] else "None"
            product_hotspots.append({
                "product_id": ps["product_id"],
                "name": ps["name"],
                "category": ps["category"],
                "price": ps["price"],
                "spec_completeness": ps["spec_completeness"],
                "delivery_sla_days": ps["delivery_sla_days"],
                "return_rate": ps["return_rate"],
                "sessions": ps["sessions"],
                "friction_sessions": ps["friction_sessions"],
                "friction_rate_pct": round(100.0 * ps["friction_sessions"] / max(1, ps["sessions"]), 1),
                "revenue_at_risk": round(ps["revenue_at_risk"], 2),
                "top_friction": top_issue,
            })
        product_hotspots.sort(key=lambda x: x["revenue_at_risk"], reverse=True)

        return {
            "kpis": {
                "total_sessions": total,
                "at_risk_sessions": len(at_risk),
                "critical_high_sessions": len(critical_high),
                "avg_risk_score": avg_risk,
                "revenue_at_risk": total_rev_at_risk,
                "projected_recoverable_revenue": projected_recovery,
                "workflows_triggered": len(self.workflow_engine.execution_log),
                "conversion_rate_pct": round(100.0 * n_converted / max(1, n_discovery), 1),
            },
            "friction_breakdown": friction_breakdown,
            "team_breakdown": team_breakdown,
            "funnel_stages": funnel_stages,
            "product_hotspots": product_hotspots,
            "ml_metrics": self.ml_metrics,
            "preprocessing_summary": self.preprocessing_summary,
        }

    def list_sessions(
        self,
        friction: Optional[str] = None,
        risk_tier: Optional[str] = None,
        team: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 80,
    ) -> List[Dict[str, Any]]:
        results = self.analyzed_sessions
        if friction and friction != "ALL":
            results = [s for s in results if s["prediction"]["predicted_friction"] == friction]
        if risk_tier and risk_tier != "ALL":
            results = [s for s in results if s["prediction"]["risk_tier"] == risk_tier]
        if team and team != "ALL":
            results = [s for s in results if s["prediction"]["owning_team"] == team]
        if search:
            q = search.strip().lower()
            results = [
                s for s in results
                if q in s["session_id"].lower()
                or q in s["anon_customer_id"].lower()
                or q in s["product_id"].lower()
                or q in s.get("product", {}).get("name", "").lower()
                or q in s["prediction"]["predicted_friction"].lower()
            ]
        # Return lightweight summary + prediction/reasoning headline for fast queue rendering
        return results[:limit]

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        return self._sessions_by_id.get(session_id)

    def simulate_session(
        self,
        scenario: str,
        product_id: Optional[str] = None,
        auto_trigger: bool = True,
    ) -> Dict[str, Any]:
        """Generate a new synthetic scenario session and run the full AI pipeline on it."""
        self._sim_counter += 1
        now = datetime.now(timezone.utc).replace(microsecond=0)
        bundle = generate_scenario_bundle(
            scenario=scenario,
            idx=self._sim_counter,
            base_time=now,
            rng=self._rng,
            override_product_id=product_id,
        )
        raw_slice = {
            "products": self.products,
            "events": bundle["events"],
            "payment_logs": bundle["payment_logs"],
            "feedback_items": bundle["feedback_items"],
            "orders": bundle["orders"],
            "ground_truth_by_customer": {bundle["customer"]["raw_customer_id"]: scenario},
        }
        processed = sessionize_and_enrich(raw_slice, classifier=self.nlp_classifier)

        # Assign unique sequential session IDs so there's no collision with SESS-0001
        created_analyzed: List[Dict[str, Any]] = []
        for s in processed["sessions"]:
            s["session_id"] = f"SESS-{len(self.analyzed_sessions) + 1:04d}"
            analyzed = self._analyze_single_session(s, auto_trigger=auto_trigger)
            self.analyzed_sessions.insert(0, analyzed)
            self._sessions_by_id[analyzed["session_id"]] = analyzed
            created_analyzed.append(analyzed)

        # Pick the primary target session (e.g., post-purchase chunk if Post-Purchase Concern)
        primary_session = created_analyzed[0]
        if scenario == "Post-Purchase Concern" and len(created_analyzed) > 1:
            pp = next((s for s in created_analyzed if s["is_post_purchase"]), created_analyzed[0])
            primary_session = pp

        return {
            "raw_sample": {
                "customer_pii_example": bundle["customer"],
                "raw_events": bundle["events"],
                "raw_feedback": bundle["feedback_items"],
                "raw_payments": bundle["payment_logs"],
                "raw_orders": bundle["orders"],
            },
            "preprocessing_metrics": processed["preprocessing_summary"],
            "analyzed_session": primary_session,
        }

    def ingest_custom_payload(self, payload: Dict[str, Any], auto_trigger: bool = True) -> Dict[str, Any]:
        """Ingest user-supplied events/payment/feedback/order payload through the live pipeline."""
        self._sim_counter += 1
        now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        raw_cid = str(payload.get("raw_customer_id", f"CUST-LIVE-{self._sim_counter}"))
        pid = str(payload.get("product_id", "SKU-101"))

        raw_events = payload.get("events", [])
        for idx, ev in enumerate(raw_events):
            ev.setdefault("event_id", f"LIVE-EV-{self._sim_counter}-{idx + 1}")
            ev.setdefault("raw_customer_id", raw_cid)
            ev.setdefault("product_id", pid)
            ev.setdefault("timestamp", now_iso)
            ev.setdefault("page", f"/product/{pid}")

        raw_payments = payload.get("payment_logs", [])
        for idx, p in enumerate(raw_payments):
            p.setdefault("payment_id", f"LIVE-PAY-{self._sim_counter}-{idx + 1}")
            p.setdefault("raw_customer_id", raw_cid)
            p.setdefault("product_id", pid)
            p.setdefault("timestamp", now_iso)

        raw_feedback = payload.get("feedback_items", [])
        if payload.get("feedback_text"):
            raw_feedback = list(raw_feedback) + [{
                "feedback_id": f"LIVE-FB-{self._sim_counter}",
                "source": "live_ingest",
                "raw_customer_id": raw_cid,
                "product_id": pid,
                "created_at": now_iso,
                "rating": payload.get("rating", 2),
                "text": str(payload["feedback_text"]),
            }]
        for fb in raw_feedback:
            fb.setdefault("raw_customer_id", raw_cid)
            fb.setdefault("product_id", pid)

        raw_orders = payload.get("orders", [])
        for o in raw_orders:
            o.setdefault("raw_customer_id", raw_cid)
            o.setdefault("product_id", pid)

        raw_slice = {
            "products": self.products,
            "events": raw_events,
            "payment_logs": raw_payments,
            "feedback_items": raw_feedback,
            "orders": raw_orders,
            "ground_truth_by_customer": {},
        }
        processed = sessionize_and_enrich(raw_slice, classifier=self.nlp_classifier)
        if not processed["sessions"]:
            raise ValueError("No valid non-noise events provided to construct a customer session.")

        created: List[Dict[str, Any]] = []
        for s in processed["sessions"]:
            s["session_id"] = f"SESS-{len(self.analyzed_sessions) + 1:04d}"
            analyzed = self._analyze_single_session(s, auto_trigger=auto_trigger)
            self.analyzed_sessions.insert(0, analyzed)
            self._sessions_by_id[analyzed["session_id"]] = analyzed
            created.append(analyzed)

        return {
            "preprocessing_metrics": processed["preprocessing_summary"],
            "analyzed_session": created[0],
        }

    def get_preprocessing_sample(self) -> Dict[str, Any]:
        """Return concrete before/after raw vs anonymized & cleaned records for audit inspection."""
        sample_events = self.raw_dataset["events"][:6]
        sample_feedback = self.raw_dataset["feedback_items"][:4]
        analyzed_sample = self.analyzed_sessions[:3]
        return {
            "summary": self.preprocessing_summary,
            "raw_events_sample": sample_events,
            "raw_feedback_sample": sample_feedback,
            "cleaned_sessions_sample": [
                {
                    "session_id": s["session_id"],
                    "anon_customer_id": s["anon_customer_id"],
                    "events_count": len(s["events"]),
                    "duration_sec": s["duration_sec"],
                    "feedback_classified": s["feedback"],
                    "predicted_friction": s["prediction"]["predicted_friction"],
                }
                for s in analyzed_sample
            ],
        }
