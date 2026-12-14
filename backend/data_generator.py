"""Synthetic e-commerce multi-signal dataset generator.

Generates realistic, cross-linked records across clickstream events, cart activity,
payment logs, product metadata, textual reviews, chat transcripts, support tickets,
and order status records. Includes deliberate raw data noise (PII, duplicate clicks,
out-of-order timestamps) to exercise the preprocessing pipeline.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple


PRODUCTS: List[Dict[str, Any]] = [
    {
        "product_id": "SKU-101",
        "name": "AeroFit Pro Running Shoes",
        "category": "Footwear",
        "price": 139.0,
        "spec_completeness": 0.48,
        "has_size_guide": False,
        "delivery_sla_days": 3,
        "free_shipping_eligible": True,
        "stock_status": "in_stock",
        "avg_rating": 4.1,
        "return_rate": 0.24,
        "shipping_fee": 0.0,
    },
    {
        "product_id": "SKU-102",
        "name": "VoltBook 14 USB-C Dock",
        "category": "Electronics",
        "price": 89.0,
        "spec_completeness": 0.52,
        "has_size_guide": True,
        "delivery_sla_days": 2,
        "free_shipping_eligible": True,
        "stock_status": "in_stock",
        "avg_rating": 3.9,
        "return_rate": 0.19,
        "shipping_fee": 0.0,
    },
    {
        "product_id": "SKU-103",
        "name": "NordicWeave Espresso Machine",
        "category": "Home & Kitchen",
        "price": 329.0,
        "spec_completeness": 0.91,
        "has_size_guide": True,
        "delivery_sla_days": 8,
        "free_shipping_eligible": False,
        "stock_status": "in_stock",
        "avg_rating": 4.6,
        "return_rate": 0.07,
        "shipping_fee": 24.99,
    },
    {
        "product_id": "SKU-104",
        "name": "Lumina Standing Desk Frame",
        "category": "Furniture",
        "price": 419.0,
        "spec_completeness": 0.87,
        "has_size_guide": True,
        "delivery_sla_days": 10,
        "free_shipping_eligible": False,
        "stock_status": "low_stock",
        "avg_rating": 4.5,
        "return_rate": 0.09,
        "shipping_fee": 39.00,
    },
    {
        "product_id": "SKU-105",
        "name": "PulseAudio ANC Headphones",
        "category": "Electronics",
        "price": 199.0,
        "spec_completeness": 0.94,
        "has_size_guide": True,
        "delivery_sla_days": 2,
        "free_shipping_eligible": True,
        "stock_status": "in_stock",
        "avg_rating": 4.7,
        "return_rate": 0.06,
        "shipping_fee": 0.0,
    },
    {
        "product_id": "SKU-106",
        "name": "TerraTrail Waterproof Jacket",
        "category": "Apparel",
        "price": 165.0,
        "spec_completeness": 0.55,
        "has_size_guide": False,
        "delivery_sla_days": 4,
        "free_shipping_eligible": True,
        "stock_status": "in_stock",
        "avg_rating": 4.0,
        "return_rate": 0.22,
        "shipping_fee": 0.0,
    },
    {
        "product_id": "SKU-107",
        "name": "StudioGlow Smart LED Lamp",
        "category": "Home & Kitchen",
        "price": 64.0,
        "spec_completeness": 0.89,
        "has_size_guide": True,
        "delivery_sla_days": 3,
        "free_shipping_eligible": True,
        "stock_status": "limited_variants",
        "avg_rating": 4.2,
        "return_rate": 0.11,
        "shipping_fee": 0.0,
    },
    {
        "product_id": "SKU-108",
        "name": "Apex Ergonomic Mechanical Keyboard",
        "category": "Electronics",
        "price": 149.0,
        "spec_completeness": 0.95,
        "has_size_guide": True,
        "delivery_sla_days": 2,
        "free_shipping_eligible": True,
        "stock_status": "in_stock",
        "avg_rating": 4.8,
        "return_rate": 0.04,
        "shipping_fee": 0.0,
    },
]

_FIRST_NAMES = ["Maya", "Liam", "Priya", "Noah", "Elena", "Marcus", "Sora", "Lucas", "Aisha", "Daniel"]
_LAST_NAMES = ["Patel", "Chen", "Rivera", "Kim", "Okafor", "Miller", "Singh", "Kowalski", "Santos", "Brooks"]

_SCENARIO_WEIGHTS = [
    ("Unclear Product Info", 0.21),
    ("Delivery Uncertainty", 0.21),
    ("Payment Failure", 0.19),
    ("Poor Recommendations", 0.14),
    ("Post-Purchase Concern", 0.13),
    ("Healthy Journey", 0.12),
]


def _pick_weighted_scenario(rng: random.Random) -> str:
    roll = rng.random()
    acc = 0.0
    for name, weight in _SCENARIO_WEIGHTS:
        acc += weight
        if roll <= acc:
            return name
    return "Healthy Journey"


def _make_customer_identity(idx: int, rng: random.Random) -> Dict[str, str]:
    fn = rng.choice(_FIRST_NAMES)
    ln = rng.choice(_LAST_NAMES)
    return {
        "raw_customer_id": f"CUST-{1000 + idx}",
        "customer_name": f"{fn} {ln}",
        "email": f"{fn.lower()}.{ln.lower()}{idx}@example.com",
        "phone": f"+1-555-{rng.randint(200,999)}-{rng.randint(1000,9999)}",
        "segment": rng.choice(["VIP", "Returning", "First-Time", "High-AOV"]),
    }


def generate_scenario_bundle(
    scenario: str,
    idx: int,
    base_time: datetime,
    rng: random.Random,
    override_product_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Build raw multi-source records for one customer journey scenario."""
    customer = _make_customer_identity(idx, rng)
    cid = customer["raw_customer_id"]

    # Select product appropriate to scenario unless overridden
    product_map = {p["product_id"]: p for p in PRODUCTS}
    if override_product_id and override_product_id in product_map:
        product = product_map[override_product_id]
    elif scenario == "Unclear Product Info":
        product = rng.choice([p for p in PRODUCTS if p["spec_completeness"] < 0.65])
    elif scenario == "Delivery Uncertainty":
        product = rng.choice([p for p in PRODUCTS if not p["free_shipping_eligible"] or p["delivery_sla_days"] >= 7])
    elif scenario == "Poor Recommendations":
        product = rng.choice([p for p in PRODUCTS if p["stock_status"] != "in_stock"] + [PRODUCTS[6], PRODUCTS[2]])
    else:
        product = rng.choice(PRODUCTS)

    pid = product["product_id"]
    events: List[Dict[str, Any]] = []
    payment_logs: List[Dict[str, Any]] = []
    feedback_items: List[Dict[str, Any]] = []
    orders: List[Dict[str, Any]] = []

    t = base_time
    seq = 0

    def add_event(
        event_type: str,
        page: str,
        delta_sec: int,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        nonlocal t, seq
        t = t + timedelta(seconds=delta_sec)
        seq += 1
        ev: Dict[str, Any] = {
            "event_id": f"EV-{idx}-{seq}",
            "raw_customer_id": cid,
            "customer_email": customer["email"],
            "customer_phone": customer["phone"],
            "segment": customer["segment"],
            "timestamp": t.isoformat(),
            "event_type": event_type,
            "page": page,
            "product_id": pid,
            "device": rng.choice(["mobile_web", "desktop", "ios_app"]),
            "referrer": rng.choice(["organic_search", "paid_social", "email_campaign", "direct"]),
        }
        if extra:
            ev.update(extra)
        events.append(ev)

    if scenario == "Unclear Product Info":
        add_event("page_view", "/home", 0)
        add_event("product_view", f"/product/{pid}", 18, {"dwell_sec": rng.randint(85, 190)})
        # Simulate accidental double-click noise for preprocessor to deduplicate
        add_event("spec_tab_click", f"/product/{pid}#specs", 2)
        add_event("spec_tab_click", f"/product/{pid}#specs", 1)
        add_event("product_compare", "/compare", 35, {"compared_skus": [pid, "SKU-105", "SKU-108"]})
        add_event("size_or_compat_check", f"/product/{pid}#guide", 24, {"dwell_sec": 62})
        add_event("product_view", f"/product/{pid}", 40, {"dwell_sec": 95})
        add_event("qa_section_view", f"/product/{pid}#qa", 22)
        add_event("add_to_cart", "/cart", 20, {"cart_value": product["price"]})
        add_event("remove_from_cart", "/cart", 48, {"cart_value": 0.0})
        add_event("session_exit", f"/product/{pid}", 15)

        feedback_items.append({
            "feedback_id": f"FB-{idx}-1",
            "source": rng.choice(["chat_transcript", "product_review"]),
            "raw_customer_id": cid,
            "product_id": pid,
            "created_at": (t + timedelta(minutes=2)).isoformat(),
            "rating": rng.choice([2, 3]),
            "text": rng.choice([
                f"Wanted to buy {product['name']} but sizing chart is missing and specs do not clarify compatibility. Reach me at {customer['email']} if updated.",
                f"Confusing product description on {product['name']}. Could not tell dimensions or supported fit before checkout.",
                f"Customer chat: Is {product['name']} compatible with my setup? Dimensions and material details are unclear on the page.",
            ]),
        })
        converted = False

    elif scenario == "Delivery Uncertainty":
        add_event("page_view", "/search", 0)
        add_event("product_view", f"/product/{pid}", 25, {"dwell_sec": rng.randint(50, 110)})
        add_event("add_to_cart", "/cart", 30, {"cart_value": product["price"]})
        add_event("shipping_estimator_check", "/cart#shipping", 18, {"estimated_fee": product["shipping_fee"], "eta_days": product["delivery_sla_days"]})
        add_event("shipping_policy_view", "/help/shipping", 22, {"dwell_sec": 55})
        add_event("checkout_start", "/checkout", 28, {"cart_value": product["price"]})
        add_event("shipping_step_view", "/checkout/shipping", 14, {"shipping_fee": product["shipping_fee"], "eta_days": product["delivery_sla_days"]})
        add_event("promo_code_attempt", "/checkout/shipping", 19, {"promo_status": "FREESHIP_INVALID"})
        add_event("checkout_abandoned", "/checkout/shipping", 32)

        feedback_items.append({
            "feedback_id": f"FB-{idx}-1",
            "source": rng.choice(["chat_transcript", "exit_survey"]),
            "raw_customer_id": cid,
            "product_id": pid,
            "created_at": (t + timedelta(minutes=1)).isoformat(),
            "rating": 2,
            "text": rng.choice([
                f"Shipping fee of ${product['shipping_fee']:.2f} appeared only at checkout and delivery takes {product['delivery_sla_days']} days with no guaranteed date.",
                f"Need {product['name']} by Friday. The checkout ETA window is vague and express delivery option is missing.",
                f"Exit survey: Unexpected delivery surcharge at checkout caused me to abandon cart. Call {customer['phone']} if express shipping available.",
            ]),
        })
        converted = False

    elif scenario == "Payment Failure":
        add_event("product_view", f"/product/{pid}", 0, {"dwell_sec": 65})
        add_event("add_to_cart", "/cart", 22, {"cart_value": product["price"]})
        add_event("checkout_start", "/checkout", 25, {"cart_value": product["price"]})
        add_event("payment_step_view", "/checkout/payment", 18)

        error_code = rng.choice(["GATEWAY_TIMEOUT", "3DS_AUTH_FAILED", "CARD_DECLINED_AVS", "UPI_BANK_TIMEOUT"])
        method = "UPI" if "UPI" in error_code else rng.choice(["Credit Card", "Debit Card"])
        retries = rng.randint(2, 4)

        for r in range(1, retries + 1):
            add_event("payment_attempt", "/checkout/payment", 16, {"attempt": r, "error_code": error_code})
            payment_logs.append({
                "payment_id": f"PAY-{idx}-{r}",
                "raw_customer_id": cid,
                "product_id": pid,
                "timestamp": (t + timedelta(seconds=2)).isoformat(),
                "amount": round(product["price"] + product["shipping_fee"], 2),
                "payment_method": method,
                "status": "FAILED",
                "error_code": error_code,
                "gateway_latency_ms": rng.randint(3200, 9800) if "TIMEOUT" in error_code else rng.randint(600, 1600),
                "retry_number": r,
            })

        add_event("checkout_abandoned", "/checkout/payment", 25)
        feedback_items.append({
            "feedback_id": f"FB-{idx}-1",
            "source": "support_ticket",
            "raw_customer_id": cid,
            "product_id": pid,
            "created_at": (t + timedelta(minutes=3)).isoformat(),
            "rating": 1,
            "text": f"Payment failed {retries} times with {error_code} on {method} while buying {product['name']}. Card works fine elsewhere, please send alternative link to {customer['email']}.",
        })
        converted = False

    elif scenario == "Poor Recommendations":
        add_event("page_view", "/home", 0)
        add_event("recommendation_impression", "/home#recommended", 8, {"rec_count": 4})
        add_event("recommendation_click", f"/product/{pid}", 10, {"source_widget": "similar_items", "price_delta_pct": 185})
        add_event("product_view", f"/product/{pid}", 12, {"dwell_sec": rng.randint(8, 22)})
        add_event("variant_out_of_stock", f"/product/{pid}", 9, {"variant": "M / Charcoal"})
        add_event("recommendation_click", "/product/SKU-104", 15, {"source_widget": "frequently_bought_together"})
        add_event("quick_bounce", "/product/SKU-104", 7, {"dwell_sec": 7})
        add_event("session_exit", "/search", 14)

        feedback_items.append({
            "feedback_id": f"FB-{idx}-1",
            "source": rng.choice(["exit_survey", "chat_transcript"]),
            "raw_customer_id": cid,
            "product_id": pid,
            "created_at": (t + timedelta(minutes=2)).isoformat(),
            "rating": 2,
            "text": rng.choice([
                f"Recommended items keep showing out-of-stock sizes and completely unrelated accessories twice my budget.",
                f"Search and recommendations for {product['category']} feel irrelevant; clicked 2 suggested items that were unavailable.",
            ]),
        })
        converted = False

    elif scenario == "Post-Purchase Concern":
        add_event("product_view", f"/product/{pid}", 0, {"dwell_sec": 75})
        add_event("add_to_cart", "/cart", 20, {"cart_value": product["price"]})
        add_event("checkout_start", "/checkout", 22, {"cart_value": product["price"]})
        add_event("payment_attempt", "/checkout/payment", 18, {"attempt": 1, "error_code": "NONE"})
        payment_logs.append({
            "payment_id": f"PAY-{idx}-1",
            "raw_customer_id": cid,
            "product_id": pid,
            "timestamp": t.isoformat(),
            "amount": round(product["price"] + product["shipping_fee"], 2),
            "payment_method": "Credit Card",
            "status": "SUCCESS",
            "error_code": "NONE",
            "gateway_latency_ms": 420,
            "retry_number": 1,
        })
        add_event("order_confirmed", "/checkout/success", 12, {"order_id": f"ORD-{5000 + idx}"})
        # Post-purchase session anxiety
        add_event("order_tracking_view", f"/orders/ORD-{5000 + idx}", 3600 * 48, {"dwell_sec": 45})
        add_event("order_tracking_view", f"/orders/ORD-{5000 + idx}", 40, {"dwell_sec": 35})
        add_event("return_policy_view", "/help/returns", 30, {"dwell_sec": 68})
        add_event("support_chat_open", "/support/chat", 20)

        order_status = rng.choice(["DELAYED_AT_HUB", "CARRIER_EXCEPTION", "RETURN_DISPUTE"])
        delay_days = rng.randint(3, 6)
        orders.append({
            "order_id": f"ORD-{5000 + idx}",
            "raw_customer_id": cid,
            "product_id": pid,
            "order_total": round(product["price"] + product["shipping_fee"], 2),
            "status": order_status,
            "promised_eta_days": product["delivery_sla_days"],
            "actual_delay_days": delay_days,
            "carrier": rng.choice(["BlueDart", "FedEx", "UPS"]),
            "created_at": base_time.isoformat(),
        })
        feedback_items.append({
            "feedback_id": f"FB-{idx}-1",
            "source": "support_ticket",
            "raw_customer_id": cid,
            "product_id": pid,
            "created_at": (t + timedelta(minutes=5)).isoformat(),
            "rating": 1,
            "text": f"Order ORD-{5000 + idx} for {product['name']} has been stuck ({order_status}) for {delay_days} extra days with no tracking update. Return portal also throws an error.",
        })
        converted = True  # Converted initially, now at post-purchase churn risk

    else:  # Healthy Journey
        add_event("page_view", "/home", 0)
        add_event("product_view", f"/product/{pid}", 20, {"dwell_sec": rng.randint(55, 120)})
        add_event("add_to_cart", "/cart", 25, {"cart_value": product["price"]})
        add_event("checkout_start", "/checkout", 20, {"cart_value": product["price"]})
        add_event("payment_attempt", "/checkout/payment", 18, {"attempt": 1, "error_code": "NONE"})
        payment_logs.append({
            "payment_id": f"PAY-{idx}-1",
            "raw_customer_id": cid,
            "product_id": pid,
            "timestamp": t.isoformat(),
            "amount": round(product["price"] + product["shipping_fee"], 2),
            "payment_method": rng.choice(["Credit Card", "Wallet", "UPI"]),
            "status": "SUCCESS",
            "error_code": "NONE",
            "gateway_latency_ms": rng.randint(250, 620),
            "retry_number": 1,
        })
        add_event("order_confirmed", "/checkout/success", 10, {"order_id": f"ORD-{5000 + idx}"})
        orders.append({
            "order_id": f"ORD-{5000 + idx}",
            "raw_customer_id": cid,
            "product_id": pid,
            "order_total": round(product["price"] + product["shipping_fee"], 2),
            "status": "DELIVERED",
            "promised_eta_days": product["delivery_sla_days"],
            "actual_delay_days": 0,
            "carrier": "UPS",
            "created_at": base_time.isoformat(),
        })
        if rng.random() < 0.55:
            feedback_items.append({
                "feedback_id": f"FB-{idx}-1",
                "source": "product_review",
                "raw_customer_id": cid,
                "product_id": pid,
                "created_at": (t + timedelta(hours=72)).isoformat(),
                "rating": 5,
                "text": f"Smooth checkout and fast delivery on {product['name']}. Specs matched accurately.",
            })
        converted = True

    # Inject occasional bot/noise event or out-of-order timestamp to test cleaning
    if rng.random() < 0.35:
        events.append({
            "event_id": f"EV-{idx}-NOISE",
            "raw_customer_id": cid,
            "customer_email": customer["email"],
            "customer_phone": customer["phone"],
            "segment": customer["segment"],
            "timestamp": (base_time + timedelta(seconds=5)).isoformat(),
            "event_type": "heartbeat_ping",
            "page": "/_health",
            "product_id": pid,
            "device": "bot_crawler",
            "referrer": "internal",
        })

    # Shuffle slightly on 20% of bundles to verify chronological sorting in cleaner
    if rng.random() < 0.25 and len(events) >= 3:
        events[1], events[2] = events[2], events[1]

    return {
        "ground_truth_friction": scenario,
        "converted": converted,
        "customer": customer,
        "product": product,
        "events": events,
        "payment_logs": payment_logs,
        "feedback_items": feedback_items,
        "orders": orders,
    }


def generate_initial_dataset(num_journeys: int = 120, seed: int = 42) -> Dict[str, Any]:
    """Generate a complete synthetic dataset across multiple days and friction types."""
    rng = random.Random(seed)
    now = datetime.now(timezone.utc).replace(microsecond=0)

    all_events: List[Dict[str, Any]] = []
    all_payments: List[Dict[str, Any]] = []
    all_feedback: List[Dict[str, Any]] = []
    all_orders: List[Dict[str, Any]] = []
    ground_truth_by_customer: Dict[str, str] = {}

    for i in range(1, num_journeys + 1):
        scenario = _pick_weighted_scenario(rng)
        hours_ago = rng.randint(1, 168)
        base_time = now - timedelta(hours=hours_ago)
        bundle = generate_scenario_bundle(scenario=scenario, idx=i, base_time=base_time, rng=rng)

        cid = bundle["customer"]["raw_customer_id"]
        ground_truth_by_customer[cid] = scenario
        all_events.extend(bundle["events"])
        all_payments.extend(bundle["payment_logs"])
        all_feedback.extend(bundle["feedback_items"])
        all_orders.extend(bundle["orders"])

    return {
        "products": PRODUCTS,
        "events": all_events,
        "payment_logs": all_payments,
        "feedback_items": all_feedback,
        "orders": all_orders,
        "ground_truth_by_customer": ground_truth_by_customer,
    }
