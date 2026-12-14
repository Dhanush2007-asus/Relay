"""Automated workflow trigger rules, execution engine, and audit logging."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List


DEFAULT_WORKFLOW_RULES: List[Dict[str, Any]] = [
    {
        "rule_id": "WF-01",
        "name": "Payment Failover & Express Pay-by-Link",
        "friction_category": "Payment Failure",
        "min_risk_score": 65,
        "target_team": "Payments",
        "channel": "Gateway + Email/SMS",
        "action": "Route customer to secondary processor and dispatch 1-click Pay-by-Link",
        "enabled": True,
        "cooldown_minutes": 60,
    },
    {
        "rule_id": "WF-02",
        "name": "Shipping Fee Waiver & Guaranteed ETA Nudge",
        "friction_category": "Delivery Uncertainty",
        "min_risk_score": 60,
        "target_team": "Marketing",
        "channel": "In-App + Email",
        "action": "Issue 24h free-shipping waiver and display guaranteed carrier delivery window",
        "enabled": True,
        "cooldown_minutes": 120,
    },
    {
        "rule_id": "WF-03",
        "name": "PDP Spec Gap Flag & Fit Concierge",
        "friction_category": "Unclear Product Info",
        "min_risk_score": 60,
        "target_team": "Product",
        "channel": "Catalog Jira + Chat",
        "action": "Create Product Ops spec-enrichment task and trigger guided fit Q&A message",
        "enabled": True,
        "cooldown_minutes": 180,
    },
    {
        "rule_id": "WF-04",
        "name": "Proactive WISMO Deflection & $15 Credit",
        "friction_category": "Post-Purchase Concern",
        "min_risk_score": 55,
        "target_team": "Customer Service",
        "channel": "Email/SMS + Carrier Ops",
        "action": "Open carrier trace escalation, apply $15 credit, and send proactive tracking link",
        "enabled": True,
        "cooldown_minutes": 240,
    },
    {
        "rule_id": "WF-05",
        "name": "Out-of-Stock Recommendation Suppressor",
        "friction_category": "Poor Recommendations",
        "min_risk_score": 55,
        "target_team": "Marketing",
        "channel": "Rec Engine + Email",
        "action": "Suppress unavailable variants in recommendation widget and email 3 in-stock picks",
        "enabled": True,
        "cooldown_minutes": 120,
    },
]


class WorkflowEngine:
    """Evaluates and triggers automated recovery workflows with audit trails."""

    def __init__(self) -> None:
        self.rules: List[Dict[str, Any]] = [dict(r) for r in DEFAULT_WORKFLOW_RULES]
        self.execution_log: List[Dict[str, Any]] = []
        self._exec_seq = 0

    def list_rules(self) -> List[Dict[str, Any]]:
        return self.rules

    def update_rule(self, rule_id: str, enabled: bool | None = None, min_risk_score: int | None = None) -> Dict[str, Any] | None:
        for r in self.rules:
            if r["rule_id"] == rule_id:
                if enabled is not None:
                    r["enabled"] = bool(enabled)
                if min_risk_score is not None:
                    r["min_risk_score"] = max(10, min(95, int(min_risk_score)))
                return r
        return None

    def evaluate_session(self, analyzed_session: Dict[str, Any], auto_execute: bool = False) -> List[Dict[str, Any]]:
        """Check which rules match an analyzed session; optionally execute enabled triggers."""
        pred = analyzed_session["prediction"]
        friction = pred["predicted_friction"]
        risk = pred["risk_score"]
        matched = []

        for rule in self.rules:
            if rule["friction_category"] == friction and risk >= rule["min_risk_score"]:
                matched.append(rule)
                if auto_execute and rule["enabled"]:
                    self.execute_trigger(analyzed_session, rule_id=rule["rule_id"], mode="auto")
        return matched

    def execute_trigger(
        self,
        analyzed_session: Dict[str, Any],
        rule_id: str | None = None,
        mode: str = "manual",
    ) -> Dict[str, Any]:
        """Record execution of a recovery workflow trigger for a session."""
        pred = analyzed_session["prediction"]
        friction = pred["predicted_friction"]

        rule = next((r for r in self.rules if r["rule_id"] == rule_id), None) if rule_id else None
        if rule is None:
            rule = next(
                (r for r in self.rules if r["friction_category"] == friction),
                {
                    "rule_id": "WF-CUSTOM",
                    "name": f"Targeted {friction} Intervention",
                    "target_team": pred["owning_team"],
                    "channel": "Multi-Channel Recovery",
                    "action": analyzed_session["reasoning"]["recommended_interventions"][0]["action_title"],
                },
            )

        self._exec_seq += 1
        est_recovered_rev = round(
            pred["revenue_at_risk"] * pred["expected_recovery_lift"],
            2,
        )
        record = {
            "execution_id": f"TRIG-{self._exec_seq:04d}",
            "timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "mode": mode,
            "rule_id": rule["rule_id"],
            "rule_name": rule["name"],
            "session_id": analyzed_session["session_id"],
            "anon_customer_id": analyzed_session["anon_customer_id"],
            "product_id": analyzed_session["product_id"],
            "friction_category": friction,
            "risk_score": pred["risk_score"],
            "target_team": rule["target_team"],
            "channel": rule["channel"],
            "action_executed": rule["action"],
            "estimated_revenue_protected": est_recovered_rev,
            "status": "DISPATCHED",
        }
        self.execution_log.insert(0, record)
        # Mark session as having triggered workflow
        analyzed_session.setdefault("triggered_workflows", []).insert(0, record)
        return record

    def get_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        return self.execution_log[:limit]
