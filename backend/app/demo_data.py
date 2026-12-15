"""Deterministic synthetic customer journey CSV generator (clearly labelled synthetic)."""

from datetime import datetime, timedelta
import json
import random
from pathlib import Path
from typing import Dict, List

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SAMPLE_CSV_PATH = DATA_DIR / "sample_journey_events.csv"

PRODUCTS = [
    ("NovaPhone 5G Pro", 499.0),
    ("AeroPulse Pro Headphones", 189.0),
    ("Lumina Ergonomic Desk Lamp", 79.0),
    ("Nimbus Mechanical Keyboard", 139.0),
    ("Vertex 4K USB-C Hub", 64.0),
    ("TerraTravel Carry-On Pack", 215.0),
    ("StudioDock Thunderbolt Stand", 269.0),
]

SEARCH_QUERIES = {
    "NovaPhone 5G Pro": "5G smartphone long battery",
    "AeroPulse Pro Headphones": "wireless noise cancelling headphones",
    "Lumina Ergonomic Desk Lamp": "adjustable LED desk lamp",
    "Nimbus Mechanical Keyboard": "compact wireless mechanical keyboard",
    "Vertex 4K USB-C Hub": "macbook usb-c 4k hub",
    "TerraTravel Carry-On Pack": "airline carry on laptop backpack",
    "StudioDock Thunderbolt Stand": "thunderbolt laptop dock stand",
}

FIRST_NAMES = [
    "Aarav", "Maya", "Liam", "Priya", "Noah", "Ananya", "Ethan", "Zara",
    "Rohan", "Sofia", "Lucas", "Meera", "Oliver", "Kavya", "Daniel", "Neha",
]
LAST_NAMES = [
    "Sharma", "Patel", "Chen", "Nair", "Brooks", "Kapoor", "Rivera", "Singh",
    "Kim", "Das", "Miller", "Verma", "Reed", "Iyer", "Cole", "Menon",
]

PAYMENT_ERRORS = [
    "CARD_DECLINED_3DS",
    "GATEWAY_TIMEOUT",
    "UPI_AUTH_FAILED",
    "INSUFFICIENT_FUNDS",
]

FEEDBACK_BANK = {
    "payment": [
        "My card failed 3D Secure verification twice and timed out.",
        "UPI payment got stuck on the confirmation screen.",
        "Checkout gateway froze after clicking Pay Now.",
        "Payment kept declining even though my card works elsewhere.",
    ],
    "delivery": [
        "Could not tell if express delivery reaches before Friday.",
        "Shipping fees jumped too high on the last checkout step.",
        "Estimated delivery window is vague for my pin code.",
        "Unexpected delivery charge appeared right before payment.",
    ],
    "product": [
        "Unsure whether the Pro or Standard model fits my laptop.",
        "Specs table did not clarify compatibility or dimensions.",
        "Too many similar variants and confusing comparison details.",
        "Missing battery life and warranty clarity on product page.",
    ],
    "recommendation": [
        "Recommended products did not match what I searched for.",
        "Suggested alternatives were irrelevant and way over budget.",
        "Search recommendations showed unrelated accessories instead of 5G phones.",
    ],
    "positive": [
        "Quick and smooth checkout experience.",
        "Easy to find specs and shipping arrived on time.",
    ],
    "ambiguous": [
        "hmm",
        "not sure",
        "ok",
    ],
}


def generate_synthetic_journey_df(num_sessions: int = 150, seed: int = 42) -> pd.DataFrame:
    """Generate a deterministic synthetic event log DataFrame with ~150 realistic sessions."""
    rng = random.Random(seed)
    base_time = datetime(2026, 12, 10, 9, 0, 0)
    rows: List[Dict] = []

    archetypes = (
        ["normal_purchase"] * 45
        + ["payment_failure"] * 25
        + ["checkout_abandonment"] * 25
        + ["delivery_uncertainty"] * 17
        + ["product_uncertainty"] * 20
        + ["poor_recommendation"] * 18
    )
    if num_sessions != len(archetypes):
        archetypes = [archetypes[i % len(archetypes)] for i in range(num_sessions)]
    rng.shuffle(archetypes)

    for idx, archetype in enumerate(archetypes, start=1):
        session_id = f"SYN-SESS-{idx:04d}"
        customer_id = f"SYN-CUST-{1000 + idx}"
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        customer_name = f"{first} {last}"
        customer_email = f"{first.lower()}.{last.lower()}{idx}@example-synthetic.test"
        channel = rng.choice(["web", "mobile_web", "ios_app"])
        device = "mobile" if channel in ("mobile_web", "ios_app") else rng.choice(["desktop", "tablet"])

        product_name, unit_price = rng.choice(PRODUCTS)
        query = SEARCH_QUERIES[product_name]
        qty = 1 if unit_price >= 180 else rng.choice([1, 2])
        cart_value = round(unit_price * qty, 2)

        t = base_time + timedelta(minutes=idx * 17 + rng.randint(0, 12))
        ev_counter = 1

        def add_event(
            event_type: str,
            page: str,
            delta_sec: int,
            c_val: float = 0.0,
            err: str = "",
            fb: str = "",
            meta: Dict = None,
        ):
            nonlocal t, ev_counter
            t = t + timedelta(seconds=delta_sec)
            rows.append(
                {
                    "session_id": session_id,
                    "customer_id": customer_id,
                    "customer_name": customer_name,
                    "customer_email": customer_email,
                    "channel": channel,
                    "device": device,
                    "event_uid": f"{session_id}-E{ev_counter:02d}",
                    "timestamp": t.isoformat(),
                    "event_type": event_type,
                    "page": page,
                    "product_name": product_name,
                    "cart_value": c_val,
                    "error_code": err,
                    "feedback_text": fb,
                    "is_synthetic": True,
                    "metadata": json.dumps(meta or {}),
                }
            )
            ev_counter += 1

        add_event("page_view", "/home", 0, 0.0)
        add_event("search", "/search", rng.randint(8, 22), 0.0, meta={"query": query})
        add_event("product_view", f"/products/{product_name.lower().replace(' ', '-')}", rng.randint(15, 40), 0.0)

        if archetype == "normal_purchase":
            add_event("add_to_cart", "/product", rng.randint(20, 50), cart_value)
            add_event("cart_view", "/cart", rng.randint(15, 35), cart_value)
            add_event("checkout_start", "/checkout", rng.randint(15, 30), cart_value)
            add_event("shipping_info", "/checkout/shipping", rng.randint(20, 55), cart_value, meta={"shipping_eta": "2-3 days", "shipping_fee": 0.0})
            add_event("payment_attempt", "/checkout/payment", rng.randint(20, 40), cart_value, meta={"method": "card"})
            fb = rng.choice(FEEDBACK_BANK["positive"]) if rng.random() < 0.25 else ""
            add_event("purchase_complete", "/checkout/success", rng.randint(8, 20), cart_value, fb=fb)

        elif archetype == "payment_failure":
            add_event("add_to_cart", "/product", rng.randint(20, 45), cart_value)
            add_event("cart_view", "/cart", rng.randint(15, 35), cart_value)
            add_event("checkout_start", "/checkout", rng.randint(15, 30), cart_value)
            add_event("shipping_info", "/checkout/shipping", rng.randint(25, 50), cart_value, meta={"shipping_fee": 0.0})
            err1 = rng.choice(PAYMENT_ERRORS)
            add_event("payment_attempt", "/checkout/payment", rng.randint(15, 30), cart_value, meta={"method": "card"})
            add_event("payment_failed", "/checkout/payment", rng.randint(6, 15), cart_value, err=err1)
            if rng.random() < 0.65:
                add_event("payment_attempt", "/checkout/payment", rng.randint(35, 85), cart_value, meta={"method": "retry"})
                err2 = err1 if rng.random() < 0.6 else rng.choice(PAYMENT_ERRORS)
                add_event("payment_failed", "/checkout/payment", rng.randint(6, 18), cart_value, err=err2)
            fb = rng.choice(FEEDBACK_BANK["payment"]) if rng.random() < 0.7 else ""
            if rng.random() < 0.45:
                add_event("support_chat", "/checkout/payment", rng.randint(20, 55), cart_value, fb=fb)
            else:
                add_event("exit_intent", "/checkout/payment", rng.randint(15, 45), cart_value, fb=fb)

        elif archetype == "checkout_abandonment":
            add_event("add_to_cart", "/product", rng.randint(20, 55), cart_value)
            add_event("cart_view", "/cart", rng.randint(25, 75), cart_value)
            add_event("checkout_start", "/checkout", rng.randint(20, 45), cart_value)
            # Layered fee shock in ~50% of checkout abandonments vs general checkout form drop
            fee = 22.0 if rng.random() < 0.45 else 8.0
            add_event(
                "shipping_info",
                "/checkout/shipping",
                rng.randint(110, 260),
                cart_value,
                meta={"shipping_fee": fee, "tax_added": True},
            )
            fb = rng.choice(FEEDBACK_BANK["ambiguous"]) if rng.random() < 0.2 else ""
            add_event("exit_intent", "/checkout/shipping", rng.randint(25, 75), cart_value, fb=fb)

        elif archetype == "delivery_uncertainty":
            # Includes layered comparison + unexpected delivery fee story from brief
            if rng.random() < 0.5:
                add_event("product_compare", "/compare", rng.randint(35, 80), 0.0, meta={"compared": 2})
            add_event("faq_delivery_check", "/shipping-policy", rng.randint(35, 90), 0.0, meta={"topic": "delivery_eta"})
            add_event("add_to_cart", "/product", rng.randint(25, 55), cart_value)
            add_event("cart_view", "/cart", rng.randint(30, 80), cart_value)
            add_event("checkout_start", "/checkout", rng.randint(25, 55), cart_value)
            add_event(
                "shipping_info",
                "/checkout/shipping",
                rng.randint(40, 120),
                cart_value,
                meta={"shipping_eta": "5-9 business days", "shipping_fee": 25.0},
            )
            add_event("faq_delivery_check", "/shipping-policy", rng.randint(130, 260), cart_value, meta={"topic": "return_and_eta"})
            fb = rng.choice(FEEDBACK_BANK["delivery"]) if rng.random() < 0.75 else ""
            if rng.random() < 0.5:
                add_event("remove_from_cart", "/cart", rng.randint(20, 45), 0.0, fb=fb)
            else:
                add_event("exit_intent", "/checkout/shipping", rng.randint(20, 50), cart_value, fb=fb)

        elif archetype == "product_uncertainty":
            add_event("product_compare", "/compare", rng.randint(45, 100), 0.0, meta={"compared": 2})
            add_event("product_view", "/products/alternative-model", rng.randint(35, 85), 0.0)
            add_event("product_compare", "/compare", rng.randint(120, 240), 0.0, meta={"compared": 3})
            add_event("add_to_cart", "/product", rng.randint(25, 55), cart_value)
            add_event("cart_view", "/cart", rng.randint(40, 100), cart_value)
            fb = rng.choice(FEEDBACK_BANK["product"]) if rng.random() < 0.75 else ""
            if rng.random() < 0.6:
                add_event("remove_from_cart", "/cart", rng.randint(25, 55), 0.0, fb=fb)
            else:
                add_event("exit_intent", "/cart", rng.randint(25, 55), cart_value, fb=fb)

        elif archetype == "poor_recommendation":
            add_event("recommendation_click", "/recommended/bundle-a", rng.randint(12, 30), 0.0, meta={"source": "search_carousel"})
            add_event("product_view", "/products/mismatched-accessory", rng.randint(6, 14), 0.0)
            add_event("recommendation_click", "/recommended/bundle-b", rng.randint(8, 15), 0.0, meta={"source": "related_items"})
            add_event("add_to_cart", "/product", rng.randint(20, 40), cart_value)
            fb = rng.choice(FEEDBACK_BANK["recommendation"]) if rng.random() < 0.75 else ""
            add_event("remove_from_cart", "/cart", rng.randint(15, 35), 0.0, fb=fb)
            add_event("exit_intent", "/search", rng.randint(10, 30), cart_value)

    return pd.DataFrame(rows)


def ensure_sample_csv(num_sessions: int = 150) -> Path:
    """Create the sample synthetic journey CSV on disk if missing or regenerate."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df = generate_synthetic_journey_df(num_sessions=num_sessions)
    df.to_csv(SAMPLE_CSV_PATH, index=False)
    return SAMPLE_CSV_PATH


if __name__ == "__main__":
    path = ensure_sample_csv(150)
    print(f"Generated synthetic dataset at {path}")
