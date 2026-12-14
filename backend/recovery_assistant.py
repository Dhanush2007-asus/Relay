"""Personalized recovery action and assisted response generator across channels."""

from __future__ import annotations

from typing import Any, Dict


def generate_assisted_responses(
    session: Dict[str, Any],
    prediction: Dict[str, Any],
    reasoning: Dict[str, Any],
) -> Dict[str, Any]:
    """Build personalized, PII-safe recovery drafts across customer & internal channels."""
    friction = prediction["predicted_friction"]
    product = session.get("product", {})
    pname = product.get("name", "your selected item")
    pid = session.get("product_id", "SKU")
    price = float(product.get("price", 0.0))
    shipping_fee = float(product.get("shipping_fee", 0.0))
    sla_days = int(product.get("delivery_sla_days", 3))
    segment = session.get("segment", "Valued")
    anon_id = session.get("anon_customer_id", "ANON-USER")
    payments = session.get("payment_logs", [])
    orders = session.get("orders", [])

    if friction == "Unclear Product Info":
        email_subject = f"Quick sizing & compatibility guide for your {pname}"
        email_body = (
            f"Hi there ({segment} Member),\n\n"
            f"We noticed you were comparing specifications for the {pname} ({pid}). "
            f"To make sure you get the exact right fit before ordering, we've attached our verified spec & sizing checklist "
            f"plus answers to the top customer questions.\n\n"
            f"Your item is reserved in your cart (${price:.2f}), and our product specialists are ready on live chat if you want a 1-on-1 fit check.\n\n"
            f"-> Complete your order with confidence"
        )
        in_app_prompt = f"Need help confirming {pname} sizing or specs? Open our 30-second Fit & Compatibility Checker."
        agent_macro = (
            f"[MACRO: SPEC_CLARIFICATION | {anon_id}] Acknowledge comparison on {pid}. "
            f"Share verified dimension/compatibility sheet and offer hassle-free 30-day exchange guarantee."
        )

    elif friction == "Delivery Uncertainty":
        email_subject = f"Guaranteed delivery & shipping waiver for your {pname}"
        email_body = (
            f"Hi there ({segment} Member),\n\n"
            f"We saw shipping options for the {pname} slowed down your checkout. "
            f"We've unlocked a complimentary shipping fee waiver (${shipping_fee:.2f} savings) and a guaranteed {max(2, sla_days - 2)}-day tracked delivery window for the next 24 hours.\n\n"
            f"-> Claim Free Expedited Shipping & Resume Checkout"
        )
        in_app_prompt = f"Checkout pause? Unlock Free Tracked Delivery (est. {max(2, sla_days - 2)} days) on {pname} right now."
        agent_macro = (
            f"[MACRO: SHIPPING_REASSURANCE | {anon_id}] Apply code FREESHIP-RECOVER to waive ${shipping_fee:.2f} fee on {pid}. "
            f"Confirm exact carrier cutoff time and guaranteed delivery window."
        )

    elif friction == "Payment Failure":
        err = payments[0].get("error_code", "GATEWAY_ERROR") if payments else "GATEWAY_ERROR"
        amount = payments[0].get("amount", price + shipping_fee) if payments else (price + shipping_fee)
        email_subject = f"Your {pname} order (${amount:.2f}) is reserved — 1-click instant checkout link"
        email_body = (
            f"Hi there ({segment} Member),\n\n"
            f"It looks like our payment gateway hit a temporary hiccup ({err}) while processing your ${amount:.2f} order for {pname}. "
            f"Your cart is safely held for 2 hours—no need to re-enter your details.\n\n"
            f"Use this secure 1-click backup checkout link (supports Card, Wallet, UPI, or Express Pay) to finish instantly.\n\n"
            f"-> Complete Payment via Backup Gateway"
        )
        in_app_prompt = f"Payment timeout detected ({err}). Switch to Express Wallet / Backup Gateway in 1 click without losing your cart."
        agent_macro = (
            f"[MACRO: PAYMENT_FAILOVER | {anon_id}] Apologize for {err} on {pid} (${amount:.2f}). "
            f"Do NOT ask customer to retry same gateway; send tokenized Pay-by-Link routed through secondary processor."
        )

    elif friction == "Poor Recommendations":
        email_subject = f"Hand-picked in-stock alternatives matching your {product.get('category', 'style')}"
        email_body = (
            f"Hi there ({segment} Member),\n\n"
            f"Some suggested variants during your recent visit were unavailable or off-match. "
            f"We refreshed your personal recommendations with 3 top-rated, in-stock {product.get('category', 'catalog')} picks matched to your price preference.\n\n"
            f"-> View Your Curated In-Stock Picks"
        )
        in_app_prompt = f"Variant unavailable? See 3 in-stock {product.get('category', 'category')} matches under ${int(price * 1.1)}."
        agent_macro = (
            f"[MACRO: CURATED_ALT | {anon_id}] Customer hit out-of-stock/mismatched recommendations around {pid}. "
            f"Share 3 verified in-stock SKUs in {product.get('category', 'category')} with similar price tier."
        )

    elif friction == "Post-Purchase Concern":
        order = orders[0] if orders else {}
        oid = order.get("order_id", "ORD-XXXX")
        delay = int(order.get("actual_delay_days", 3))
        carrier = order.get("carrier", "our carrier")
        email_subject = f"Proactive update on Order {oid} + $15 loyalty credit"
        email_body = (
            f"Hi there ({segment} Member),\n\n"
            f"We noticed your Order {oid} ({pname}) is experiencing a {delay}-day transit delay with {carrier}. "
            f"Our operations team has already opened a priority carrier trace so you don't have to wait in support queues.\n\n"
            f"As an apology for the delay, we've added a $15 credit to your account and enabled instant self-service return/exchange protection if you need it.\n\n"
            f"-> Track Live Priority Status for {oid}"
        )
        in_app_prompt = f"Priority Alert for {oid}: Carrier trace active (+{delay}d delay). $15 apology credit applied automatically."
        agent_macro = (
            f"[MACRO: WISMO_PROACTIVE | {anon_id} | {oid}] Acknowledge {delay}d {carrier} delay immediately. "
            f"Confirm priority trace ticket ID, $15 goodwill credit, and verify return portal is unlocked."
        )

    else:
        email_subject = f"Thank you for choosing {pname}!"
        email_body = (
            f"Hi there ({segment} Member),\n\n"
            f"Thank you for your recent order of {pname}. Everything is on track! "
            f"Once delivered, we'd love to hear your quick review."
        )
        in_app_prompt = f"Order smooth! Show post-purchase care guide & loyalty perks for {pname}."
        agent_macro = f"[MACRO: HEALTHY_FOLLOWUP | {anon_id}] No friction detected; standard loyalty nurture eligible."

    primary_intervention = reasoning["recommended_interventions"][0]
    internal_ticket = (
        f"[{primary_intervention['target_team'].upper()} TEAM ACTION] "
        f"Session {session['session_id']} ({anon_id}) | Risk: {prediction['risk_score']}/100 ({prediction['risk_tier']}) | "
        f"Friction: {friction} | SKU: {pid} | Action: {primary_intervention['action_title']} — {primary_intervention['description']}"
    )

    return {
        "email_subject": email_subject,
        "email_body": email_body,
        "in_app_prompt": in_app_prompt,
        "support_agent_macro": agent_macro,
        "internal_team_alert": internal_ticket,
    }
