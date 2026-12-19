"""Hybrid explainable friction detection, ranked causal hypotheses, prefix prediction, and non-double-counting risk scorer."""

import json
from typing import Dict, List, Optional

from .models import CustomerFeedback, CustomerSession, JourneyEvent

RISK_LABEL = "Friction Risk Indicator (0-100 heuristic weighted score; not a validated probability)"


def _risk_level_for_score(score: int) -> str:
    if score >= 80:
        return "critical"
    if score >= 60:
        return "high"
    if score >= 30:
        return "medium"
    return "low"


def _parse_meta(ev: JourneyEvent) -> Dict:
    if not ev.metadata_json:
        return {}
    try:
        parsed = json.loads(ev.metadata_json)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _event_evidence(ev: JourneyEvent, detail: str) -> Dict:
    return {
        "event_uid": ev.event_uid,
        "timestamp": ev.timestamp.isoformat(),
        "event_type": ev.event_type,
        "page": ev.page or "/",
        "error_code": ev.error_code,
        "detail": detail,
    }


def extract_shipping_fee(events: List[JourneyEvent]) -> float:
    """Return the highest shipping fee recorded in event metadata."""
    fee = 0.0
    for ev in events:
        meta = _parse_meta(ev)
        raw_fee = meta.get("shipping_fee")
        if isinstance(raw_fee, (int, float)) and raw_fee > fee:
            fee = float(raw_fee)
    return round(fee, 2)


def _evaluate_event_slice(
    events_sorted: List[JourneyEvent],
    feedback_themes: set,
    is_final_slice: bool = True,
) -> Dict:
    """Single shared evaluator for both full sessions and mid-session prefixes events[:k]."""
    if not events_sorted:
        return {
            "primary_category": "none",
            "detected_categories": [],
            "risk_score": 0,
            "risk_level": "low",
            "score_breakdown": [],
            "causal_hypotheses": [],
            "evidence": [],
            "likely_root_cause": "No events observed.",
            "explanation": "No events observed.",
            "in_session_trigger": None,
        }

    event_types = [e.event_type for e in events_sorted]
    purchased = any(et == "purchase_complete" for et in event_types)
    checkout_attempts = sum(1 for et in event_types if et in {"checkout_start", "payment_attempt"})
    payment_failures = sum(1 for et in event_types if et == "payment_failed")
    cart_value = round(max((float(e.cart_value or 0.0) for e in events_sorted), default=0.0), 2)

    gaps = [
        (events_sorted[i].timestamp - events_sorted[i - 1].timestamp).total_seconds()
        for i in range(1, len(events_sorted))
    ]
    max_gap = max(gaps) if gaps else 0.0
    shipping_fee = extract_shipping_fee(events_sorted)

    evidence: List[Dict] = []
    seen_ev_uids = set()

    def add_ev(ev: JourneyEvent, detail: str):
        if ev.event_uid not in seen_ev_uids:
            seen_ev_uids.add(ev.event_uid)
            evidence.append(_event_evidence(ev, detail))

    hypotheses_raw: List[Dict] = []

    # 1. Payment Friction
    payment_failed_events = [e for e in events_sorted if e.event_type == "payment_failed"]
    if payment_failed_events or ("payment_issue" in feedback_themes and not purchased):
        for ev in payment_failed_events:
            add_ev(ev, f"Payment failed with error code '{ev.error_code or 'UNKNOWN'}' on {ev.page}")
        err_codes = sorted({e.error_code for e in payment_failed_events if e.error_code})
        err_str = ", ".join(err_codes) if err_codes else "gateway/auth issue"
        pts = 35 if payment_failures >= 2 else (28 if payment_failures == 1 else 15)
        hypotheses_raw.append(
            {
                "category": "payment_friction",
                "cause": f"Checkout payment failure ({err_str}) blocked order completion",
                "signal_points": pts,
                "evidence_summary": f"{payment_failures} failed payment event(s) ({err_str}) across {checkout_attempts} checkout attempt(s).",
            }
        )

    # 2. Delivery Uncertainty / Unexpected Delivery Charge Shock
    delivery_faq_events = [e for e in events_sorted if e.event_type == "faq_delivery_check"]
    shipping_events = [e for e in events_sorted if e.event_type == "shipping_info"]
    has_fee_shock = (
        not purchased
        and shipping_fee > 0
        and (shipping_fee >= 15.0 or (cart_value > 0 and shipping_fee / cart_value >= 0.10))
    )
    has_delivery_signal = not purchased and (
        len(delivery_faq_events) > 0
        or "delivery_concern" in feedback_themes
        or has_fee_shock
    )
    if has_delivery_signal:
        for ev in delivery_faq_events:
            add_ev(ev, f"Checked delivery/shipping policy ({ev.page}) without completing purchase")
        if has_fee_shock and shipping_events:
            add_ev(
                shipping_events[-1],
                f"Unexpected shipping fee (${shipping_fee:.2f}) surfaced on {shipping_events[-1].page}",
            )
        elif not delivery_faq_events and shipping_events:
            add_ev(shipping_events[-1], f"Delivery concern reported on {shipping_events[-1].page}")

        cause_txt = (
            f"Unexpected delivery charge shock (${shipping_fee:.2f} fee added at checkout)"
            if has_fee_shock and not delivery_faq_events
            else "Delivery timeline uncertainty or shipping cost friction"
        )
        pts = 22 if (has_fee_shock and len(delivery_faq_events) > 0) else (20 if has_fee_shock else 18)
        hypotheses_raw.append(
            {
                "category": "delivery_uncertainty",
                "cause": cause_txt,
                "signal_points": pts,
                "evidence_summary": (
                    f"Shipping fee ${shipping_fee:.2f}, {len(delivery_faq_events)} delivery FAQ check(s), max pause {max_gap:.0f}s."
                ),
            }
        )

    # 3. Poor Recommendations / Search Mismatch
    rec_events = [e for e in events_sorted if e.event_type == "recommendation_click"]
    remove_events = [e for e in events_sorted if e.event_type == "remove_from_cart"]
    quick_bounces = 0
    for i, ev in enumerate(events_sorted[:-1]):
        if ev.event_type == "recommendation_click":
            dwell = (events_sorted[i + 1].timestamp - ev.timestamp).total_seconds()
            if dwell < 20:
                quick_bounces += 1
    has_rec_mismatch = not purchased and (
        (len(rec_events) >= 2 and (quick_bounces >= 1 or len(remove_events) >= 1))
        or "recommendation_mismatch" in feedback_themes
    )
    if has_rec_mismatch:
        for ev in rec_events:
            add_ev(ev, f"Clicked recommended item ({ev.page}) without conversion")
        for ev in remove_events:
            add_ev(ev, f"Removed mismatched item from cart on {ev.page}")
        hypotheses_raw.append(
            {
                "category": "poor_recommendation",
                "cause": "Search/recommendation mismatch led to rapid bounce or cart removal",
                "signal_points": 19,
                "evidence_summary": f"{len(rec_events)} recommendation click(s), {quick_bounces} quick bounce(s) <20s, {len(remove_events)} removal(s).",
            }
        )

    # 4. Product Uncertainty / Comparison Loop
    compare_events = [e for e in events_sorted if e.event_type == "product_compare"]
    has_product_signal = not purchased and (
        len(compare_events) >= 2
        or (len(remove_events) >= 1 and len(compare_events) >= 1)
        or "product_confusion" in feedback_themes
    )
    if has_product_signal:
        for ev in compare_events:
            add_ev(ev, f"Repeated product comparison on {ev.page}")
        for ev in remove_events:
            add_ev(ev, f"Removed item from cart on {ev.page}")
        hypotheses_raw.append(
            {
                "category": "product_uncertainty",
                "cause": "Product comparison ambiguity or missing specification/fit confidence",
                "signal_points": 16,
                "evidence_summary": f"{len(compare_events)} product comparison(s) and {len(remove_events)} cart removal(s) without purchase.",
            }
        )

    # 5. Late-stage Checkout Abandonment
    checkout_events = [e for e in events_sorted if e.event_type in {"checkout_start", "shipping_info", "payment_attempt"}]
    if checkout_attempts >= 1 and not purchased:
        if checkout_events:
            add_ev(checkout_events[-1], f"Reached checkout stage '{checkout_events[-1].event_type}' without purchase")
        # Only add standalone checkout abandonment hypothesis if no stronger specific checkout blocker exists
        if not payment_failed_events and not has_delivery_signal:
            hypotheses_raw.append(
                {
                    "category": "checkout_abandonment",
                    "cause": "Late-stage checkout drop-off (form friction, tax/total shock, or hesitation)",
                    "signal_points": 25,
                    "evidence_summary": f"Initiated checkout ({checkout_attempts} attempt(s), max gap {max_gap:.0f}s) with ${cart_value:.2f} in cart.",
                }
            )
    elif not hypotheses_raw and is_final_slice and not purchased and (cart_value > 0 or "add_to_cart" in event_types):
        add_ev(events_sorted[-1], f"Abandoned cart (${cart_value:.2f}) after '{events_sorted[-1].event_type}'")
        hypotheses_raw.append(
            {
                "category": "checkout_abandonment",
                "cause": "Cart abandonment prior to checkout initiation",
                "signal_points": 20,
                "evidence_summary": f"Added ${cart_value:.2f} to cart and exited on '{events_sorted[-1].event_type}'.",
            }
        )

    escalation_events = [e for e in events_sorted if e.event_type in {"support_chat", "exit_intent"}]
    if not purchased:
        for ev in escalation_events:
            add_ev(ev, f"Session escalated or exited via '{ev.event_type}' on {ev.page}")

    # Rank hypotheses by signal strength (tie-break preserves deterministic priority)
    priority_rank = {
        "payment_friction": 0,
        "delivery_uncertainty": 1,
        "poor_recommendation": 2,
        "product_uncertainty": 3,
        "checkout_abandonment": 4,
    }
    hypotheses_raw.sort(key=lambda h: (-h["signal_points"], priority_rank.get(h["category"], 99)))

    total_sig = sum(h["signal_points"] for h in hypotheses_raw) or 1
    causal_hypotheses: List[Dict] = [
        {
            "rank": idx,
            "category": h["category"],
            "cause": h["cause"],
            "confidence_share_pct": round((h["signal_points"] / total_sig) * 100.0, 1),
            "signal_points": h["signal_points"],
            "evidence_summary": h["evidence_summary"],
            "is_hypothesis": True,
        }
        for idx, h in enumerate(hypotheses_raw, start=1)
    ]

    detected_categories = [h["category"] for h in causal_hypotheses]
    primary_category = causal_hypotheses[0]["category"] if causal_hypotheses else "none"

    # Transparent Weighted Risk Scoring (0-100, non-double-counting across 4 mutually exclusive dimensions)
    breakdown: List[Dict] = []

    if purchased:
        outcome_pts = 0
        outcome_detail = "Purchase completed successfully."
        outcome_uids = [e.event_uid for e in events_sorted if e.event_type == "purchase_complete"]
    elif checkout_attempts >= 1:
        outcome_pts = 30
        outcome_detail = "Reached checkout without completing purchase."
        outcome_uids = [e.event_uid for e in checkout_events[-2:]]
    elif cart_value > 0 or "add_to_cart" in event_types:
        outcome_pts = 20
        outcome_detail = "Items added to cart without checkout completion."
        outcome_uids = [e.event_uid for e in events_sorted if e.event_type == "add_to_cart"][-2:]
    else:
        outcome_pts = 5
        outcome_detail = "Browsing activity without cart or checkout commitment."
        outcome_uids = [events_sorted[-1].event_uid]
    breakdown.append(
        {
            "factor": "Outcome & Funnel Stage",
            "points": outcome_pts,
            "detail": outcome_detail,
            "evidence_uids": outcome_uids,
        }
    )

    if payment_failures >= 2:
        pay_pts, pay_detail = 35, f"{payment_failures} payment failures recorded (capped at repeated-failure tier)."
        pay_uids = [e.event_uid for e in payment_failed_events]
    elif payment_failures == 1:
        pay_pts, pay_detail = 28, "1 payment failure recorded at checkout."
        pay_uids = [e.event_uid for e in payment_failed_events]
    elif "payment_issue" in feedback_themes and not purchased:
        pay_pts, pay_detail = 15, "Feedback indicates payment friction."
        pay_uids = []
    else:
        pay_pts, pay_detail, pay_uids = 0, "", []
    if pay_pts > 0:
        breakdown.append(
            {
                "factor": "Payment Gate Friction",
                "points": pay_pts,
                "detail": pay_detail,
                "evidence_uids": pay_uids,
            }
        )

    if not purchased and has_delivery_signal:
        hes_pts = 20 if has_fee_shock else 18
        hes_detail = (
            f"Unexpected delivery fee (${shipping_fee:.2f}) or shipping uncertainty without conversion."
        )
        hes_uids = [e.event_uid for e in (delivery_faq_events + shipping_events)[-3:]]
    elif not purchased and (has_rec_mismatch or has_product_signal):
        hes_pts = 17 if has_rec_mismatch else 16
        hes_detail = (
            "Search/recommendation mismatch bounce loop."
            if has_rec_mismatch
            else "Product comparison or cart removal hesitation loop."
        )
        hes_uids = [e.event_uid for e in (rec_events + compare_events + remove_events)[-3:]]
    elif not purchased and max_gap >= 90:
        hes_pts, hes_detail = 10, f"Extended pause between steps ({max_gap:.0f}s max gap)."
        hes_uids = []
    else:
        hes_pts, hes_detail, hes_uids = 0, "", []
    if hes_pts > 0:
        breakdown.append(
            {
                "factor": "Behavioural Hesitation",
                "points": hes_pts,
                "detail": hes_detail,
                "evidence_uids": hes_uids,
            }
        )

    val_pts = 0
    if not purchased:
        if cart_value >= 150:
            val_pts += 10
        elif cart_value >= 75:
            val_pts += 5
        if escalation_events:
            val_pts += 5
        val_pts = min(15, val_pts)
    if val_pts > 0:
        breakdown.append(
            {
                "factor": "Cart Value & Exit/Support Signal",
                "points": val_pts,
                "detail": f"Cart value ${cart_value:.2f}" + (" with exit/support signal." if escalation_events else "."),
                "evidence_uids": [e.event_uid for e in escalation_events[-2:]],
            }
        )

    risk_score = min(100, max(0, sum(b["points"] for b in breakdown)))
    risk_level = _risk_level_for_score(risk_score)

    if causal_hypotheses:
        likely_root_cause = causal_hypotheses[0]["cause"] + "."
        explanation = " | ".join(
            f"#{h['rank']} {h['category'].replace('_', ' ')} ({h['confidence_share_pct']}%): {h['evidence_summary']}"
            for h in causal_hypotheses
        )
    else:
        likely_root_cause = "No blocking friction detected; session progressed normally."
        explanation = (
            "Purchase completed cleanly without payment errors or abandonment signals."
            if purchased
            else "Low-intent browsing session with no cart or checkout abandonment."
        )

    # Real-time in-session trigger suggestion (for prefix/mid-session prediction)
    trigger: Optional[str] = None
    if not purchased and risk_score >= 45:
        if primary_category == "payment_friction":
            trigger = "Trigger instant backup payment modal (UPI / Wallet / Retry)"
        elif primary_category == "delivery_uncertainty":
            trigger = (
                f"Show Free Express Shipping waiver banner (removes ${shipping_fee:.2f} fee)"
                if has_fee_shock
                else "Display guaranteed 2-3 day pin-code delivery badge"
            )
        elif primary_category == "poor_recommendation":
            trigger = "Refresh carousel with spec- & budget-matched alternatives"
        elif primary_category == "product_uncertainty":
            trigger = "Open inline 1-click spec comparison & fit helper"
        else:
            trigger = "Show transparent checkout summary & cart-save prompt"

    return {
        "primary_category": primary_category,
        "detected_categories": detected_categories,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "score_breakdown": breakdown,
        "causal_hypotheses": causal_hypotheses,
        "evidence": evidence,
        "likely_root_cause": likely_root_cause,
        "explanation": explanation,
        "in_session_trigger": trigger,
    }


def analyze_session_friction(
    session: CustomerSession,
    events: List[JourneyEvent],
    feedback_items: List[CustomerFeedback],
) -> Dict:
    """Analyze full session friction plus step-by-step mid-session prefix predictions events[:k]."""
    events_sorted = sorted(events, key=lambda e: e.timestamp)
    feedback_themes = {f.predicted_theme for f in feedback_items if not f.is_ambiguous}

    # Evaluate mid-session prefix predictions before final exit (and up to final step)
    prefix_trajectory: List[Dict] = []
    for k in range(1, len(events_sorted) + 1):
        sub_events = events_sorted[:k]
        ev_k = sub_events[-1]
        # Only reveal NLP feedback once the full session or support/exit event is reached
        themes_k = feedback_themes if k == len(events_sorted) else set()
        slice_res = _evaluate_event_slice(sub_events, themes_k, is_final_slice=(k == len(events_sorted)))
        prefix_trajectory.append(
            {
                "step_index": k,
                "event_uid": ev_k.event_uid,
                "event_type": ev_k.event_type,
                "page": ev_k.page or "/",
                "timestamp": ev_k.timestamp.isoformat(),
                "risk_score": slice_res["risk_score"],
                "risk_level": slice_res["risk_level"],
                "predicted_primary_cause": slice_res["primary_category"],
                "in_session_trigger": slice_res["in_session_trigger"],
            }
        )

    final_res = _evaluate_event_slice(events_sorted, feedback_themes, is_final_slice=True)
    final_res["risk_label"] = RISK_LABEL
    final_res["prefix_trajectory"] = prefix_trajectory
    return final_res
