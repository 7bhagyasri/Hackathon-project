"""Transparent, deterministic recovery intervention scenario simulator.

All outputs are illustrative scenario estimates derived from user-editable
assumptions. They are NOT measured conversion uplift or causal predictions.
"""

from typing import Dict, List

SCENARIO_DISCLOSURE = (
    "Scenario estimate — not measured uplift or a validated prediction. "
    "Results are deterministic calculations from the assumptions shown below. "
    "Run a controlled A/B experiment before adopting an intervention in production."
)

DEFAULT_INTERVENTIONS: List[Dict] = [
    {
        "key": "payment_retry_assist",
        "label": "Payment Retry / Alternate Payment Link",
        "description": "Offer 1-click UPI, wallet, or alternate card checkout without re-entering shipping details.",
        "default_cost_per_session": 0.25,
        "default_response_low": 0.08,
        "default_response_mid": 0.16,
        "default_response_high": 0.26,
        "best_for": ["payment_friction"],
    },
    {
        "key": "delivery_clarification",
        "label": "Delivery Info & ETA Clarification",
        "description": "Display pin-code delivery estimate, dispatch SLA, and return pickup terms clearly.",
        "default_cost_per_session": 0.10,
        "default_response_low": 0.04,
        "default_response_mid": 0.09,
        "default_response_high": 0.15,
        "best_for": ["delivery_uncertainty"],
    },
    {
        "key": "product_faq_assist",
        "label": "Product Specs / FAQ Assistance",
        "description": "Send concise compatibility table, sizing guidance, and spec-matched alternatives.",
        "default_cost_per_session": 0.15,
        "default_response_low": 0.03,
        "default_response_mid": 0.08,
        "default_response_high": 0.14,
        "best_for": ["product_uncertainty", "poor_recommendation"],
    },
    {
        "key": "human_support_callback",
        "label": "Human Support Callback / Assisted Chat",
        "description": "Route high-value sessions to a specialist for direct troubleshooting and Q&A.",
        "default_cost_per_session": 6.50,
        "default_response_low": 0.07,
        "default_response_mid": 0.15,
        "default_response_high": 0.25,
        "best_for": ["payment_friction", "product_uncertainty", "checkout_abandonment"],
    },
    {
        "key": "free_shipping_incentive",
        "label": "Free-Shipping Waiver Incentive",
        "description": "Waive checkout shipping fee for qualified carts instead of offering a blanket percentage discount.",
        "default_cost_per_session": 12.00,
        "default_response_low": 0.06,
        "default_response_mid": 0.13,
        "default_response_high": 0.22,
        "best_for": ["delivery_uncertainty", "checkout_abandonment"],
    },
    {
        "key": "targeted_discount_10pct",
        "label": "Targeted 10% Discount (Use Selectively)",
        "description": "Apply a 10% order credit only where margin allows and zero-cost fixes are insufficient.",
        "default_cost_per_session": 0.0,  # computed as 10% of cart value when not overridden
        "discount_rate": 0.10,
        "default_response_low": 0.07,
        "default_response_mid": 0.14,
        "default_response_high": 0.24,
        "best_for": ["checkout_abandonment"],
    },
]

INTERVENTION_MAP = {item["key"]: item for item in DEFAULT_INTERVENTIONS}


def _compute_case(
    session_count: int,
    total_cart_value: float,
    gross_margin_rate: float,
    baseline_conversion_rate: float,
    incremental_conversion_rate: float,
    fixed_cost_per_session: float,
    discount_rate: float,
) -> Dict:
    """Compute one deterministic scenario point (low, mid, or high)."""
    # Incremental conversion cannot exceed remaining non-converting headroom
    effective_total_conv = min(1.0, baseline_conversion_rate + incremental_conversion_rate)
    actual_incremental_rate = max(0.0, effective_total_conv - baseline_conversion_rate)

    expected_incremental_orders = session_count * actual_incremental_rate
    avg_cart_value = (total_cart_value / session_count) if session_count > 0 else 0.0
    expected_gross_value = expected_incremental_orders * avg_cart_value
    expected_gross_margin = expected_gross_value * gross_margin_rate

    # Total fixed outreach/support cost across all targeted sessions + discount cost on converted orders
    fixed_cost_total = session_count * fixed_cost_per_session
    discount_cost_total = expected_gross_value * discount_rate
    total_incentive_cost = fixed_cost_total + discount_cost_total

    estimated_net_value = expected_gross_margin - total_incentive_cost

    return {
        "effective_total_conversion_rate": round(effective_total_conv, 4),
        "incremental_conversion_rate": round(actual_incremental_rate, 4),
        "expected_incremental_orders": round(expected_incremental_orders, 2),
        "expected_gross_value": round(expected_gross_value, 2),
        "expected_gross_margin": round(expected_gross_margin, 2),
        "incentive_and_ops_cost": round(total_incentive_cost, 2),
        "estimated_net_value": round(estimated_net_value, 2),
    }


def compare_recovery_scenarios(
    session_count: int,
    total_cart_value: float,
    gross_margin_rate: float,
    baseline_conversion_rate: float,
    interventions: List[Dict],
) -> Dict:
    """Compare recovery interventions deterministically under transparent assumptions."""
    if session_count < 0:
        raise ValueError("session_count cannot be negative.")
    if total_cart_value < 0:
        raise ValueError("total_cart_value cannot be negative.")
    if not (0.0 <= gross_margin_rate <= 1.0):
        raise ValueError("gross_margin_rate must be between 0.0 and 1.0.")
    if not (0.0 <= baseline_conversion_rate <= 1.0):
        raise ValueError("baseline_conversion_rate must be between 0.0 and 1.0.")

    results: List[Dict] = []

    for spec in interventions:
        key = spec["key"]
        meta = INTERVENTION_MAP.get(key)
        label = spec.get("label") or (meta["label"] if meta else key.replace("_", " ").title())
        fixed_cost = float(spec.get("cost_per_session", meta["default_cost_per_session"] if meta else 0.0))
        discount_rate = float(spec.get("discount_rate", meta.get("discount_rate", 0.0) if meta else 0.0))
        low_rate = float(spec.get("response_low", meta["default_response_low"] if meta else 0.02))
        mid_rate = float(spec.get("response_mid", meta["default_response_mid"] if meta else 0.06))
        high_rate = float(spec.get("response_high", meta["default_response_high"] if meta else 0.10))

        if fixed_cost < 0:
            raise ValueError(f"cost_per_session cannot be negative for '{key}'.")
        if not (0.0 <= discount_rate <= 1.0):
            raise ValueError(f"discount_rate must be between 0.0 and 1.0 for '{key}'.")
        for r_name, r_val in [("response_low", low_rate), ("response_mid", mid_rate), ("response_high", high_rate)]:
            if not (0.0 <= r_val <= 1.0):
                raise ValueError(f"{r_name} must be between 0.0 and 1.0 for '{key}'.")
        if not (low_rate <= mid_rate <= high_rate):
            raise ValueError(f"Response range for '{key}' must satisfy response_low <= response_mid <= response_high.")

        low_case = _compute_case(
            session_count, total_cart_value, gross_margin_rate, baseline_conversion_rate,
            low_rate, fixed_cost, discount_rate,
        )
        mid_case = _compute_case(
            session_count, total_cart_value, gross_margin_rate, baseline_conversion_rate,
            mid_rate, fixed_cost, discount_rate,
        )
        high_case = _compute_case(
            session_count, total_cart_value, gross_margin_rate, baseline_conversion_rate,
            high_rate, fixed_cost, discount_rate,
        )

        results.append(
            {
                "key": key,
                "label": label,
                "description": meta["description"] if meta else "Custom scenario intervention.",
                "best_for": meta["best_for"] if meta else [],
                "assumptions": {
                    "cost_per_session": round(fixed_cost, 2),
                    "discount_rate": round(discount_rate, 4),
                    "response_low": round(low_rate, 4),
                    "response_mid": round(mid_rate, 4),
                    "response_high": round(high_rate, 4),
                },
                "low": low_case,
                "mid": mid_case,
                "high": high_case,
                "validation_recommendation": (
                    "Validate with a randomized holdout / A-B experiment on this cohort before scaling."
                ),
            }
        )

    formulas = [
        "effective_total_conversion = min(1.0, baseline_conversion + assumed_incremental_rate)",
        "expected_incremental_orders = session_count * (effective_total_conversion - baseline_conversion)",
        "expected_gross_value = expected_incremental_orders * (total_cart_value / session_count)",
        "expected_gross_margin = expected_gross_value * gross_margin_rate",
        "incentive_and_ops_cost = (session_count * cost_per_session) + (expected_gross_value * discount_rate)",
        "estimated_net_value = expected_gross_margin - incentive_and_ops_cost",
    ]

    return {
        "disclosure": SCENARIO_DISCLOSURE,
        "cohort": {
            "session_count": session_count,
            "total_cart_value": round(total_cart_value, 2),
            "average_cart_value": round((total_cart_value / session_count) if session_count > 0 else 0.0, 2),
            "gross_margin_rate": round(gross_margin_rate, 4),
            "baseline_conversion_rate": round(baseline_conversion_rate, 4),
        },
        "formulas": formulas,
        "scenarios": results,
    }
