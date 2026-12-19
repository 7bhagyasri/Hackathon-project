"""Grounded deterministic Customer Experience Assistant for JourneyPulse AI 2.0.

Provides instant troubleshooting for payment errors, delivery/shipping questions,
and product comparison/alternatives using observed session facts and configured
playbooks—without external LLM hallucination risk or unverified claims.
"""

import json
import re
from typing import Any, Dict, List, Optional

from .friction_engine import extract_shipping_fee
from .models import CustomerSession, JourneyEvent
from .nlp_engine import detect_feedback_language
from .recovery_engine import PRODUCT_ALTERNATIVES

ASSISTANT_DISCLOSURE = (
    "Grounded deterministic assistant using observed session facts and verified support "
    "playbooks (no external generative LLM or fabricated promises)."
)

PAYMENT_ERROR_PLAYBOOKS: Dict[str, str] = {
    "CARD_DECLINED_3DS": (
        "3D Secure (OTP/bank challenge) failed or timed out. Recommend retrying with UPI, "
        "a digital wallet, or an alternate card with 3DS/OTP notifications enabled."
    ),
    "GATEWAY_TIMEOUT": (
        "The payment gateway did not respond in time. Wait 60 seconds before retrying to avoid "
        "duplicate holds, or switch directly to UPI / wallet checkout."
    ),
    "UPI_AUTH_FAILED": (
        "UPI collect/intent approval expired or was declined in the UPI app. Retry via UPI QR/intent "
        "or switch to card/netbanking."
    ),
    "INSUFFICIENT_FUNDS": (
        "Issuer declined due to balance/limit checks. Suggest an alternate card, UPI account, "
        "or split/wallet payment option."
    ),
}


def _extract_shipping_eta(events: List[JourneyEvent]) -> Optional[str]:
    for ev in reversed(events):
        if not ev.metadata_json:
            continue
        try:
            meta = json.loads(ev.metadata_json)
            if isinstance(meta, dict) and meta.get("shipping_eta"):
                return str(meta["shipping_eta"])
        except Exception:
            continue
    return None


def _detect_intent(msg_lower: str) -> str:
    if any(
        kw in msg_lower
        for kw in [
            "pay", "card", "upi", "otp", "3ds", "decline", "timeout", "billing",
            "wallet", "failed", "పేమెంట్", "కార్డ్", "avvaledu", "kaledu",
        ]
    ):
        return "payment_help"
    if any(
        kw in msg_lower
        for kw in [
            "ship", "deliver", "eta", "pin", "fee", "charge", "return", "courier",
            "డెలివరీ", "షిప్పింగ్", "eppudu", "vastundi",
        ]
    ):
        return "delivery_info"
    if any(
        kw in msg_lower
        for kw in [
            "spec", "compat", "size", "compare", "alternative", "warranty", "battery",
            "recommend", "similar", "model", "స్పెసిఫికేషన్", "వారంటీ", "ardham",
        ]
    ):
        return "product_faq"
    if any(kw in msg_lower for kw in ["cart", "checkout", "resume", "order", "ఆర్డర్"]):
        return "order_recovery"
    return "general_help"


def generate_assistant_reply(
    message: str,
    session: Optional[CustomerSession] = None,
    events: Optional[List[JourneyEvent]] = None,
) -> Dict[str, Any]:
    """Generate a transparent, fact-grounded support reply for a customer query."""
    cleaned = (message or "").strip()
    if not cleaned:
        raise ValueError("Assistant message cannot be empty.")

    lang = detect_feedback_language(cleaned)
    msg_lower = cleaned.lower()
    events_sorted = sorted(events or [], key=lambda e: e.timestamp)

    product = next((e.product_name for e in reversed(events_sorted) if e.product_name), None)
    error_code = next((e.error_code for e in reversed(events_sorted) if e.error_code), None)
    shipping_fee = extract_shipping_fee(events_sorted) if events_sorted else 0.0
    shipping_eta = _extract_shipping_eta(events_sorted) if events_sorted else None
    cart_value = float(session.cart_value or 0.0) if session else 0.0

    # Check if user explicitly mentions a known payment error code
    for known_code in PAYMENT_ERROR_PLAYBOOKS:
        if known_code.lower() in msg_lower:
            error_code = known_code
            break

    intent = _detect_intent(msg_lower)
    grounded_facts: List[str] = []
    suggested_actions: List[str] = []

    if session:
        grounded_facts.append(f"Session: {session.session_key} ({session.purchase_status})")
        if cart_value > 0:
            grounded_facts.append(f"Observed peak cart: ${cart_value:.2f}")
    if product:
        grounded_facts.append(f"Product: {product}")
    if error_code:
        grounded_facts.append(f"Payment error code: {error_code}")
    if shipping_fee > 0:
        grounded_facts.append(f"Observed shipping fee: ${shipping_fee:.2f}")
    if shipping_eta:
        grounded_facts.append(f"Recorded shipping ETA: {shipping_eta}")

    is_telugu = lang in {"te", "te_en_mixed", "tenglish"}
    te_prefix = (
        "మీ సెషన్ వివరాల ఆధారంగా సమాచారం:\n" if lang == "te" else ""
    )

    if intent == "payment_help":
        playbook = PAYMENT_ERROR_PLAYBOOKS.get(
            error_code or "",
            "Temporary checkout gateway or card verification interruption detected. "
            "Recommend trying UPI, a digital wallet, or an alternate card.",
        )
        reply = (
            f"{te_prefix}"
            + (
                f"Observed payment error `{error_code}`"
                + (f" for {product}" if product else "")
                + (f" (${cart_value:.2f})" if cart_value > 0 else "")
                + f": {playbook}"
                if error_code
                else f"Payment Troubleshooting Guidance: {playbook}"
            )
        )
        if is_telugu:
            reply += "\n\n(తెలుగు సారాంశం: పేమెంట్ సమస్యకు UPI, వాలెట్ లేదా మరొక కార్డుతో సురక్షితంగా మళ్లీ ప్రయత్నించండి. డబుల్ ఛార్జ్ కాకుండా 60 సెకన్లు వేచి ఉండండి.)"
        suggested_actions = [
            "Generate 1-click backup payment link (UPI / Wallet)",
            "Verify no duplicate pending authorization before retry",
        ]

    elif intent == "delivery_info":
        eta_text = shipping_eta or "2–3 business days for standard pin codes (subject to checkout pin-code check)"
        if shipping_fee > 0:
            fee_text = f"Observed shipping charge in session: ${shipping_fee:.2f}."
            waiver_note = (
                " For carts ≥ $75, consider a targeted shipping waiver instead of a blanket percentage discount."
                if cart_value >= 75
                else " Free-shipping eligibility threshold applies at $75."
            )
        else:
            fee_text = "No extra shipping surcharge was recorded in the current session."
            waiver_note = ""
        reply = (
            f"{te_prefix}Delivery & Return Guidance"
            + (f" for {product}" if product else "")
            + f": Estimated dispatch window is {eta_text}. {fee_text}{waiver_note} "
            "Standard 14-day return pickup terms apply where eligible."
        )
        if is_telugu:
            reply += "\n\n(తెలుగు సారాంశం: డెలివరీ సమయం సాధారణంగా 2–3 పని దినాలు. పిన్ కోడ్ మరియు షిప్పింగ్ ఫీజు వివరాలు చెక్అవుట్ లో స్పష్టంగా చూపబడతాయి.)"
        suggested_actions = [
            "Show pin-code delivery date badge before checkout",
            "Highlight 14-day return pickup policy",
        ]

    elif intent == "product_faq":
        alts = PRODUCT_ALTERNATIVES.get(
            product or "",
            ["Top-Rated Mid-Tier Alternative", "Best-Value Standard Edition"],
        )
        reply = (
            f"{te_prefix}Product & Compatibility Guidance"
            + (f" for {product}" if product else "")
            + f": Check port/sizing compatibility and battery/warranty specs side-by-side. "
            f"Comparable curated alternatives: {', '.join(alts)}."
        )
        if is_telugu:
            reply += "\n\n(తెలుగు సారాంశం: ప్రొడక్ట్ స్పెసిఫికేషన్స్ మరియు సరిపోయే ప్రత్యామ్నాయ మోడల్స్ పక్కపక్కనే పోల్చి చూడవచ్చు.)"
        suggested_actions = [
            "Open side-by-side specification comparison",
            "Offer human specialist fit check if still uncertain",
        ]

    elif intent == "order_recovery":
        reply = (
            f"{te_prefix}Cart & Checkout Assistance: "
            + (
                f"Session {session.session_key} has ${cart_value:.2f} in basket ({session.purchase_status}). "
                if session
                else "No specific session attached. "
            )
            + "Provide an upfront total breakdown (item + shipping + tax) and a single-step checkout resume link."
        )
        suggested_actions = [
            "Review session in Recovery Center before human approval",
        ]

    else:
        reply = (
            f"{te_prefix}I can help with: (1) Payment errors (3DS/UPI/gateway timeouts), "
            "(2) Delivery timelines & shipping charges, and (3) Product specs & alternatives. "
            "Select a session on the left to ground answers in real observed session events."
        )
        suggested_actions = [
            "Ask about a payment error code (e.g. CARD_DECLINED_3DS)",
            "Ask about shipping fees or product compatibility",
        ]

    return {
        "intent": intent,
        "language_detected": lang,
        "reply": reply,
        "grounded_facts": grounded_facts,
        "suggested_actions": suggested_actions,
        "disclosure": ASSISTANT_DISCLOSURE,
    }
