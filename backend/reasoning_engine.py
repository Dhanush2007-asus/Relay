"""Causal explanation engine connecting customer behavior with likely business causes and team interventions."""

from __future__ import annotations

from typing import Any, Dict, List


def build_causal_explanation(
    session: Dict[str, Any],
    prediction: Dict[str, Any],
) -> Dict[str, Any]:
    """Generate structured causal explanations and cross-team recovery interventions."""
    friction = prediction["predicted_friction"]
    feats = prediction["features"]
    product = session.get("product", {})
    payments = session.get("payment_logs", [])
    feedback = session.get("feedback", [])
    orders = session.get("orders", [])

    pname = product.get("name", session.get("product_id", "Product"))
    pid = session.get("product_id", "SKU")
    spec_pct = int(round(float(product.get("spec_completeness", 0.85)) * 100))
    return_pct = int(round(float(product.get("return_rate", 0.08)) * 100))
    shipping_fee = float(product.get("shipping_fee", 0.0))
    sla_days = int(product.get("delivery_sla_days", 3))

    observed_signals: List[str] = []
    interventions: List[Dict[str, Any]] = []

    if friction == "Unclear Product Info":
        if feats["spec_tab_clicks"] > 0 or feats["size_compat_checks"] > 0:
            observed_signals.append(
                f"Customer checked specs/compatibility {int(feats['spec_tab_clicks'] + feats['size_compat_checks'])}x and compared {int(feats['product_compares'])} items."
            )
        if feats["cart_removals"] > 0:
            observed_signals.append("Added item to cart, then removed it after reviewing Q&A/details.")
        observed_signals.append(
            f"Product {pid} ({pname}) has only {spec_pct}% spec completeness, {'no size guide' if not product.get('has_size_guide', True) else 'partial sizing info'}, and a {return_pct}% historical return rate."
        )
        if feedback:
            observed_signals.append(f"NLP classified customer feedback as '{feedback[0]['theme']}' (sentiment {feedback[0]['sentiment_score']}).")

        likely_cause = (
            f"Incomplete product metadata ({spec_pct}% spec completeness) and missing fit/compatibility guidance on {pname} "
            f"created purchase uncertainty during comparison, causing cart removal."
        )
        business_impact = (
            f"Pre-purchase confidence gap drives both immediate cart abandonment and elevated {return_pct}% return rates when buyers guess."
        )
        interventions = [
            {
                "action_title": "Launch Interactive Fit & Compatibility Assistant on PDP",
                "target_team": "Product",
                "urgency": "High",
                "channel": "In-App / PDP",
                "expected_impact": "+31% PDP-to-cart retention",
                "description": f"Enrich {pid} spec table above 90% completeness, attach verified size/compatibility chart, and surface top Q&A answers above the fold.",
            },
            {
                "action_title": "Trigger Guided Product Q&A Recovery Outreach",
                "target_team": "Customer Service",
                "urgency": "Immediate",
                "channel": "Email / Chat",
                "expected_impact": "+24% session recovery",
                "description": f"Send personalized specification & fit confirmation for {pname} with a 1-click return-to-cart link.",
            },
        ]

    elif friction == "Delivery Uncertainty":
        observed_signals.append(
            f"Customer inspected shipping estimator/policy {int(feats['shipping_checks'])}x before abandoning at checkout shipping step."
        )
        if feats["promo_failures"] > 0:
            observed_signals.append("Attempted invalid free-shipping promo code prior to abandonment.")
        observed_signals.append(
            f"SKU {pid} carries a ${shipping_fee:.2f} shipping fee and a {sla_days}-day unguaranteed SLA window."
        )
        if feedback:
            observed_signals.append(f"Customer feedback theme: '{feedback[0]['theme']}' citing shipping surprise/ETA ambiguity.")

        likely_cause = (
            f"Late disclosure of ${shipping_fee:.2f} shipping cost at checkout combined with an unguaranteed {sla_days}-day ETA window "
            f"triggered price-shock and delivery-date anxiety."
        )
        business_impact = (
            "Late-funnel checkout drop-off wastes acquisition spend and inflates pre-purchase 'Where is shipping info?' contacts."
        )
        interventions = [
            {
                "action_title": "Display Guaranteed Delivery Date & Shipping Threshold Early",
                "target_team": "Operations",
                "urgency": "High",
                "channel": "PDP & Cart Drawer",
                "expected_impact": "+38% checkout completion",
                "description": f"Expose dynamic zip-code ETA badge on {pid} PDP and offer transparent expedited shipping option before checkout.",
            },
            {
                "action_title": "Issue Targeted Free-Shipping Recovery Incentive",
                "target_team": "Marketing",
                "urgency": "Immediate",
                "channel": "Email / SMS",
                "expected_impact": "+41% abandoned-cart recovery",
                "description": f"Auto-send a 24-hour shipping fee waiver (${shipping_fee:.2f} credit) or express upgrade to recover high-intent checkout.",
            },
        ]

    elif friction == "Payment Failure":
        failed_logs = [p for p in payments if p.get("status") == "FAILED"]
        err_codes = sorted({str(p.get("error_code", "UNKNOWN")) for p in failed_logs}) or ["GATEWAY_ERROR"]
        methods = sorted({str(p.get("payment_method", "Card")) for p in failed_logs}) or ["Card"]
        max_lat = int(feats["payment_max_latency_ms"])

        observed_signals.append(
            f"{int(feats['payment_failures'])} failed payment attempt(s) via {', '.join(methods)} with error code(s): {', '.join(err_codes)}."
        )
        if max_lat > 2000:
            observed_signals.append(f"Peak payment gateway latency hit {max_lat} ms (timeout threshold exceeded).")
        if feedback:
            observed_signals.append(f"Support ticket opened under '{feedback[0]['theme']}' theme (sentiment {feedback[0]['sentiment_score']}).")

        likely_cause = (
            f"Transient payment infrastructure failure ({', '.join(err_codes)}) and high gateway latency ({max_lat} ms) "
            f"blocked an otherwise high-intent buyer at the final payment step."
        )
        business_impact = (
            "Direct, immediate revenue loss on fully committed orders plus acute customer frustration and duplicate support tickets."
        )
        interventions = [
            {
                "action_title": "Activate Instant Secondary Payment Gateway & Express Link",
                "target_team": "Payments",
                "urgency": "Immediate",
                "channel": "Checkout & Recovery Link",
                "expected_impact": "+56% payment recovery",
                "description": f"Failover {err_codes[0]} traffic to backup processor and dispatch 1-click tokenized Pay-by-Link (Wallet/UPI/Card).",
            },
            {
                "action_title": "Proactive Payment Retry Concierge Message",
                "target_team": "Customer Service",
                "urgency": "Immediate",
                "channel": "Email / SMS",
                "expected_impact": "-65% payment-related tickets",
                "description": "Confirm cart reservation for 2 hours and offer frictionless alternative checkout methods.",
            },
        ]

    elif friction == "Poor Recommendations":
        observed_signals.append(
            f"Customer clicked {int(feats['recommendation_clicks'])} recommended item(s) followed by {int(feats['quick_bounces'])} quick bounce(s) (<10s)."
        )
        if feats["out_of_stock_hits"] > 0:
            observed_signals.append(f"Encountered {int(feats['out_of_stock_hits'])} out-of-stock variant(s) via recommendation widget.")
        if feedback:
            observed_signals.append(f"Exit feedback matched '{feedback[0]['theme']}' highlighting price/variant mismatch.")

        likely_cause = (
            f"Recommendation engine surfaced out-of-stock variants or poorly calibrated price tiers around {pname}, "
            f"eroding discovery relevance."
        )
        business_impact = (
            "Depresses session depth, lowers cross-sell attach rates, and increases bounce rate on curated landing journeys."
        )
        interventions = [
            {
                "action_title": "Filter Out-of-Stock SKUs & Re-Rank by Price Affinity",
                "target_team": "Marketing",
                "urgency": "High",
                "channel": "Recommendation Engine",
                "expected_impact": "+28% discovery CTR-to-cart",
                "description": "Enforce real-time inventory availability filter and ±30% price-band constraints on 'Similar Items' carousel.",
            },
            {
                "action_title": "Send Curated In-Stock Alternative Bundle",
                "target_team": "Product",
                "urgency": "Medium",
                "channel": "Email / In-App",
                "expected_impact": "+19% re-engagement",
                "description": f"Deliver 3 in-stock alternatives matched to the customer's browsed category ({product.get('category', 'Catalog')}).",
            },
        ]

    elif friction == "Post-Purchase Concern":
        order = orders[0] if orders else {}
        order_id = order.get("order_id", "ORD-XXXX")
        order_status = order.get("status", "DELAYED")
        delay_days = int(order.get("actual_delay_days", feats["order_delay_days"]))
        carrier = order.get("carrier", "Carrier")

        observed_signals.append(
            f"Order {order_id} ({carrier}) is flagged '{order_status}' with {delay_days} day(s) delay beyond promised SLA."
        )
        observed_signals.append(
            f"Customer checked order tracking {int(feats['order_tracking_views'])}x, viewed return policy {int(feats['return_policy_views'])}x, and opened support chat."
        )
        if feedback:
            observed_signals.append(f"Ticket classified as '{feedback[0]['theme']}' with sentiment {feedback[0]['sentiment_score']}.")

        likely_cause = (
            f"Carrier hub exception ({order_status}, +{delay_days}d delay) on {order_id} without proactive milestone notification "
            f"triggered WISMO ('Where Is My Order') anxiety and return consideration."
        )
        business_impact = (
            "Drives high-cost support escalations, potential order cancellation/returns, and steep drop in repeat purchase loyalty."
        )
        interventions = [
            {
                "action_title": "Proactive Delay Apology + Live Carrier Escalation",
                "target_team": "Customer Service",
                "urgency": "Immediate",
                "channel": "Email / SMS",
                "expected_impact": "+48% retention & CSAT lift",
                "description": f"Notify customer on {order_id} status before they wait in queue, issue $15 loyalty credit, and verify return portal access.",
            },
            {
                "action_title": "Flag Carrier Route SLA Breach to Logistics Ops",
                "target_team": "Operations",
                "urgency": "High",
                "channel": "Ops Escalation",
                "expected_impact": "-30% repeat WISMO tickets",
                "description": f"Open carrier trace with {carrier} for {order_id} and throttle SLA promise on affected lanes.",
            },
        ]

    else:  # Healthy Journey
        observed_signals.append("Customer progressed smoothly from PDP to cart and completed checkout on first attempt.")
        if payments:
            observed_signals.append(f"Payment succeeded in {int(payments[0].get('gateway_latency_ms', 400))} ms with zero errors.")
        likely_cause = "Product expectations, shipping transparency, and payment execution aligned cleanly."
        business_impact = "Healthy conversion and positive post-purchase sentiment; ideal candidate for post-delivery advocacy."
        interventions = [
            {
                "action_title": "Schedule Post-Delivery Review & Loyalty Nurture",
                "target_team": "Marketing",
                "urgency": "Low",
                "channel": "Email",
                "expected_impact": "+12% repeat purchase rate",
                "description": "No recovery needed. Trigger standard thank-you sequence and verified review request after delivery.",
            }
        ]

    return {
        "observed_signals": observed_signals,
        "causal_chain": {
            "behavior": observed_signals[0] if observed_signals else "Standard browsing behavior",
            "root_cause": likely_cause,
            "business_impact": business_impact,
        },
        "narrative_explanation": f"{likely_cause} {business_impact}",
        "recommended_interventions": interventions,
    }
