"""Margin-aware recovery recommendation and personalized message draft generator."""

from typing import Dict, List

from .friction_engine import extract_shipping_fee
from .models import CustomerFeedback, CustomerSession, JourneyEvent

PRODUCT_ALTERNATIVES: Dict[str, List[str]] = {
    "NovaPhone 5G Pro": ["NovaPhone 5G Lite ($399)", "PixelCore 5G Standard ($449)"],
    "AeroPulse Pro Headphones": ["AeroPulse Studio Wired ($129)", "SoundWave Lite ANC ($149)"],
    "Lumina Ergonomic Desk Lamp": ["Lumina Compact Clip Lamp ($54)", "StudioGlow Pro Bar ($89)"],
    "Nimbus Mechanical Keyboard": ["Nimbus Low-Profile 75% ($109)", "KeyCraft Silent Pro ($129)"],
    "Vertex 4K USB-C Hub": ["Vertex Dual-HDMI Dock ($74)", "PortHub Compact 6-in-1 ($49)"],
    "TerraTravel Carry-On Pack": ["TerraTravel Daypack 24L ($145)", "Nomad Weekender 35L ($199)"],
    "StudioDock Thunderbolt Stand": ["StudioDock Mini Riser ($179)", "ProDesk Dual Arm Stand ($219)"],
}

ESTIMATED_GROSS_MARGIN_RATE = 0.35


def _first_name(session: CustomerSession) -> str:
    if session.customer_name:
        return session.customer_name.strip().split()[0]
    return "there"


def _primary_product(events: List[JourneyEvent]) -> str:
    for ev in reversed(events):
        if ev.product_name:
            return ev.product_name
    return "your selected item"


def _latest_error(events: List[JourneyEvent]) -> str:
    for ev in reversed(events):
        if ev.error_code:
            return ev.error_code
    return "payment verification issue"


def generate_recovery_recommendation(
    session: CustomerSession,
    events: List[JourneyEvent],
    feedback_items: List[CustomerFeedback],
    friction: Dict,
) -> Dict:
    """Generate margin-aware recovery intervention, incentive estimate, and personalized draft."""
    category = friction["primary_category"]
    risk_score = friction["risk_score"]
    name = _first_name(session)
    product = _primary_product(events)
    cart_val = session.cart_value
    shipping_fee = extract_shipping_fee(events)
    alternatives = PRODUCT_ALTERNATIVES.get(product, ["Top-Rated Mid-Tier Alternative", "Best-Value Bundle Option"])

    if risk_score >= 60:
        priority = "high"
    elif risk_score >= 30:
        priority = "medium"
    else:
        priority = "low"

    gross_margin_est = round(cart_val * ESTIMATED_GROSS_MARGIN_RATE, 2)
    incentive_cost = 0.0
    alt_list: List[str] = []

    if category == "payment_friction":
        err = _latest_error(events)
        intervention_type = "Zero-Cost Backup Payment Link (UPI / Wallet / Retry)"
        suggested_next_action = (
            f"Send 1-click backup payment link (UPI / Wallet / Alternate Card) to bypass '{err}'. "
            f"No discount needed—100% margin preserved."
        )
        subject = f"Quick fix for your {product} checkout"
        draft = (
            f"Hi {name},\n\n"
            f"We noticed your payment attempt for {product} (${cart_val:.2f}) ran into a temporary "
            f"processing issue ({err}). Your cart is safely saved for 24 hours.\n\n"
            f"Complete your order in one click using UPI, wallet, or an alternate card without re-entering shipping details."
        )
    elif category == "delivery_uncertainty":
        if shipping_fee > 0 and (shipping_fee >= 15.0 or (cart_val > 0 and shipping_fee / cart_val >= 0.10)):
            incentive_cost = min(shipping_fee, 18.0) if cart_val >= 75 else 0.0
            intervention_type = (
                "Margin-Safe Free Delivery Waiver"
                if incentive_cost > 0
                else "Free-Shipping Threshold Nudge"
            )
            suggested_next_action = (
                f"Waive ${incentive_cost:.2f} delivery fee instead of offering a blanket % discount "
                f"(saves margin vs 15% promo); display guaranteed 2-3 day ETA upfront."
                if incentive_cost > 0
                else f"Offer free shipping when cart reaches $75 (only ${max(0, 75 - cart_val):.2f} away) and show pin-code ETA."
            )
        else:
            intervention_type = "Guaranteed Delivery ETA & Hassle-Free Return Assurance"
            suggested_next_action = (
                "Send pin-code-specific delivery date confirmation and highlight 14-day free return pickup ($0 incentive cost)."
            )
        subject = f"Delivery update & shipping coverage for {product}"
        draft = (
            f"Hi {name},\n\n"
            f"Still checking delivery options for {product} (${cart_val:.2f})? "
            + (
                f"We have unlocked complimentary tracked express shipping (waiving the ${shipping_fee:.2f} delivery fee) with 24-hour dispatch."
                if incentive_cost > 0
                else "Your order qualifies for tracked 2-3 business day dispatch with guaranteed delivery dates and 14-day free returns."
            )
            + "\n\nResume your saved cart in one click whenever you're ready."
        )
    elif category == "poor_recommendation":
        alt_list = alternatives
        intervention_type = "Spec- & Budget-Matched Alternative Product Picks"
        suggested_next_action = (
            f"Replace mismatched recommendations with curated price-band matches ({', '.join(alt_list)}); $0 margin giveaway."
        )
        subject = f"Better-matched alternatives for your {product} search"
        draft = (
            f"Hi {name},\n\n"
            f"It looks like our earlier suggestions weren't the right match alongside {product}. "
            f"Based on your search, customers with similar requirements preferred:\n"
            f"- {alt_list[0]}\n- {alt_list[1]}\n\n"
            f"Compare them side-by-side or reply with what feature matters most to you."
        )
    elif category == "product_uncertainty":
        alt_list = alternatives
        intervention_type = "Side-by-Side Spec Clarification & Top-Rated Alternative"
        suggested_next_action = (
            f"Send concise compatibility/spec sheet for {product} plus curated alternative ({alt_list[0]}); $0 discount needed."
        )
        subject = f"Quick spec guide for {product} (+ top alternatives)"
        draft = (
            f"Hi {name},\n\n"
            f"Comparing options around {product} (${cart_val:.2f})? Here is a quick compatibility summary, "
            f"plus a top-rated alternative ({alt_list[0]}) in case you prefer a different spec balance.\n\n"
            f"Reply with your setup or model and our specialist will confirm fit in minutes."
        )
    elif category == "checkout_abandonment":
        if cart_val >= 200:
            incentive_cost = 10.0
            intervention_type = "Cart Reservation + Targeted $10 High-Value Nudge"
            suggested_next_action = (
                "Send 1-click checkout resume with upfront total breakdown and $10 high-value order credit (protects ~90% of gross margin)."
            )
        else:
            intervention_type = "Cart Reservation Reminder & Transparent Total Breakdown"
            suggested_next_action = (
                "Send single-step checkout resume link with upfront tax/shipping breakdown ($0 incentive cost)."
            )
        subject = f"Your {product} is still reserved in your cart"
        draft = (
            f"Hi {name},\n\n"
            f"You left {product} (${cart_val:.2f}) at checkout earlier. Your basket is reserved with full pricing shown upfront"
            + ("—and we added a $10 checkout completion credit valid for 24 hours." if incentive_cost > 0 else ".")
            + "\n\nPick up right where you left off in one step."
        )
    else:
        gross_margin_est = 0.0
        intervention_type = "No Immediate Recovery Needed (Low Friction / Completed)"
        suggested_next_action = (
            "Order completed cleanly; optionally send delivery tracking & setup guide."
            if session.purchased
            else "No intervention needed; keep in standard nurture segment."
        )
        subject = f"Thank you for visiting — {product}"
        draft = f"Hi {name},\n\nThank you for exploring {product}. Let us know if you need any assistance!"

    net_margin_protected = round(max(0.0, gross_margin_est - incentive_cost), 2)

    return {
        "friction_category": category,
        "priority": priority,
        "intervention_type": intervention_type,
        "suggested_next_action": suggested_next_action,
        "message_subject": subject,
        "message_draft": draft,
        "estimated_incentive_cost": round(incentive_cost, 2),
        "estimated_net_margin_protected": net_margin_protected,
        "recommended_alternatives": alt_list,
    }
