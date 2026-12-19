"""Configurable external Email (SMTP) & SMS (Twilio REST) dispatch engine.

Safety & Honesty Guarantees:
- Never simulates or claims a real Email/SMS was sent if provider credentials are absent.
- Requires human approval (status == 'approved'), verified customer consent,
  and a clean suppression list check before contacting any external provider.
"""

from email.message import EmailMessage
import os
import smtplib
from typing import Dict, Optional
import uuid

import httpx


class DispatchConfigError(ValueError):
    """Raised when external messaging provider credentials are not configured."""


class DispatchPolicyError(ValueError):
    """Raised when consent, human approval, or suppression checks fail."""


def get_provider_status() -> Dict[str, bool]:
    """Return whether real SMTP email or Twilio SMS environment configs are set."""
    smtp_ready = bool(
        os.getenv("JOURNEYPULSE_SMTP_HOST", "").strip()
        and os.getenv("JOURNEYPULSE_SMTP_FROM", "").strip()
    )
    twilio_ready = bool(
        os.getenv("JOURNEYPULSE_TWILIO_ACCOUNT_SID", "").strip()
        and os.getenv("JOURNEYPULSE_TWILIO_AUTH_TOKEN", "").strip()
        and os.getenv("JOURNEYPULSE_TWILIO_FROM", "").strip()
    )
    return {
        "email_provider_configured": smtp_ready,
        "sms_provider_configured": twilio_ready,
    }


def send_email_via_smtp(recipient: str, subject: str, body: str) -> str:
    """Send a real email via configured SMTP server and return a message ID."""
    host = os.getenv("JOURNEYPULSE_SMTP_HOST", "").strip()
    sender = os.getenv("JOURNEYPULSE_SMTP_FROM", "").strip()
    if not host or not sender:
        raise DispatchConfigError(
            "Email provider is not configured. Set JOURNEYPULSE_SMTP_HOST and "
            "JOURNEYPULSE_SMTP_FROM environment variables to enable SMTP dispatch."
        )
    if not recipient or "@" not in recipient:
        raise DispatchPolicyError("Valid recipient email address is required for email dispatch.")

    port = int(os.getenv("JOURNEYPULSE_SMTP_PORT", "587"))
    username = os.getenv("JOURNEYPULSE_SMTP_USER", "").strip()
    password = os.getenv("JOURNEYPULSE_SMTP_PASS", "").strip()
    use_tls = os.getenv("JOURNEYPULSE_SMTP_USE_TLS", "true").strip().lower() != "false"

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg_id = f"<journeypulse-{uuid.uuid4().hex}@local>"
    msg["Message-ID"] = msg_id
    msg.set_content(body)

    with smtplib.SMTP(host, port, timeout=15) as server:
        if use_tls:
            server.starttls()
        if username and password:
            server.login(username, password)
        server.send_message(msg)
    return msg_id


def send_sms_via_twilio(recipient_phone: str, body: str) -> str:
    """Send a real SMS via Twilio REST API and return the provider SID."""
    sid = os.getenv("JOURNEYPULSE_TWILIO_ACCOUNT_SID", "").strip()
    token = os.getenv("JOURNEYPULSE_TWILIO_AUTH_TOKEN", "").strip()
    sender = os.getenv("JOURNEYPULSE_TWILIO_FROM", "").strip()
    if not sid or not token or not sender:
        raise DispatchConfigError(
            "SMS provider is not configured. Set JOURNEYPULSE_TWILIO_ACCOUNT_SID, "
            "JOURNEYPULSE_TWILIO_AUTH_TOKEN, and JOURNEYPULSE_TWILIO_FROM environment variables."
        )
    if not recipient_phone or len(recipient_phone.strip()) < 8:
        raise DispatchPolicyError("Valid E.164 recipient phone number is required for SMS dispatch.")

    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    resp = httpx.post(
        url,
        data={"From": sender, "To": recipient_phone.strip(), "Body": body[:1500]},
        auth=(sid, token),
        timeout=15.0,
    )
    if resp.status_code >= 400:
        raise DispatchPolicyError(f"Twilio API rejected message (HTTP {resp.status_code}).")
    payload = resp.json()
    return str(payload.get("sid") or f"twilio-{uuid.uuid4().hex}")


def dispatch_recovery_message(
    *,
    channel: str,
    status: str,
    consent_verified: bool,
    is_suppressed: bool,
    recipient: Optional[str],
    subject: str,
    body: str,
) -> Dict[str, str]:
    """Enforce approval, consent, and suppression policies before real provider dispatch."""
    if status != "approved":
        raise DispatchPolicyError(
            "Recovery action must be human-approved (status='approved') before external dispatch."
        )
    if not consent_verified:
        raise DispatchPolicyError(
            "Customer consent must be verified before external dispatch."
        )
    if is_suppressed:
        raise DispatchPolicyError(
            "Recipient is on the opt-out/suppression list; external dispatch blocked."
        )

    norm_channel = (channel or "email").strip().lower()
    if norm_channel == "email":
        receipt = send_email_via_smtp(recipient or "", subject, body)
        return {"channel": "email", "provider": "smtp", "provider_message_id": receipt}
    if norm_channel == "sms":
        receipt = send_sms_via_twilio(recipient or "", body)
        return {"channel": "sms", "provider": "twilio", "provider_message_id": receipt}

    raise DispatchConfigError(
        f"External provider dispatch is only supported for 'email' (SMTP) or 'sms' (Twilio), "
        f"not '{norm_channel}'."
    )
