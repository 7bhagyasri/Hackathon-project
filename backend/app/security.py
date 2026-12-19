"""Security configuration, upload validation, and PII-safe helpers for JourneyPulse AI 2.0.

Local development demo mode runs without mandatory authentication by default so the
hackathon prototype starts cleanly. Production deployments must configure explicit
CORS origins, persistent storage, TLS termination, and authentication.
"""

import os
import re
from typing import Dict, List, Optional

MAX_UPLOAD_BYTES = int(os.getenv("JOURNEYPULSE_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))  # 10 MB
MAX_EVENT_BATCH_SIZE = int(os.getenv("JOURNEYPULSE_MAX_EVENT_BATCH", "500"))
MAX_METADATA_KEYS = 20
MAX_METADATA_BYTES = 4096

SENSITIVE_KEY_PATTERN = re.compile(
    r"(?:^|[^a-z0-9])(password|passwd|secret|token|card|card_number|cc_?num|cvv|cvc|ssn|pan|iban|routing|pin|pin_code|auth_?code)(?:$|[^a-z0-9])",
    re.IGNORECASE,
)

DEFAULT_DEV_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


def get_allowed_origins() -> List[str]:
    """Return environment-configured CORS origins, defaulting to local Vite origins."""
    raw = os.getenv("JOURNEYPULSE_CORS_ORIGINS", "").strip()
    if not raw:
        return list(DEFAULT_DEV_ORIGINS)
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or list(DEFAULT_DEV_ORIGINS)


def is_demo_local_mode() -> bool:
    """Return True when auth is not enforced (local-only prototype mode)."""
    return os.getenv("JOURNEYPULSE_ENV", "development").strip().lower() != "production" and not bool(
        os.getenv("JOURNEYPULSE_API_KEY", "").strip()
    )


def validate_csv_upload_meta(filename: Optional[str], size_bytes: int) -> None:
    """Validate uploaded CSV extension and byte size limits."""
    if filename and not filename.lower().endswith(".csv"):
        raise ValueError("Invalid file type. Only .csv files are supported.")
    if size_bytes <= 0:
        raise ValueError("Uploaded CSV file is empty.")
    if size_bytes > MAX_UPLOAD_BYTES:
        limit_mb = MAX_UPLOAD_BYTES / (1024 * 1024)
        raise ValueError(f"Uploaded file exceeds maximum allowed size ({limit_mb:.1f} MB).")


def sanitize_metadata(metadata: Optional[Dict]) -> Dict:
    """Strip sensitive keys and bound metadata payload size for safe persistence."""
    if not metadata or not isinstance(metadata, dict):
        return {}
    cleaned: Dict = {}
    for key, val in metadata.items():
        if len(cleaned) >= MAX_METADATA_KEYS:
            break
        key_str = str(key).strip()[:64]
        if not key_str or SENSITIVE_KEY_PATTERN.search(key_str):
            continue
        if isinstance(val, (str, int, float, bool)) or val is None:
            cleaned[key_str] = val[:240] if isinstance(val, str) else val
        else:
            cleaned[key_str] = str(val)[:240]
    return cleaned


def mask_email(email: Optional[str]) -> Optional[str]:
    """Mask an email address for logs or privacy-conscious display."""
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        return f"{local[:1]}***@{domain}"
    return f"{local[:2]}***@{domain}"


def mask_name(name: Optional[str]) -> Optional[str]:
    """Mask a customer name unless already anonymized."""
    if not name:
        return None
    cleaned = name.strip()
    if not cleaned or cleaned == "Anonymized Customer":
        return cleaned or None
    parts = cleaned.split()
    masked_parts = [f"{p[:2]}***" if len(p) > 2 else f"{p[:1]}***" for p in parts]
    return " ".join(masked_parts)


def safe_runtime_config(user_count: int = 0) -> Dict:
    """Return non-secret configuration status safe for UI display."""
    from .dispatch_engine import get_provider_status

    api_key_set = bool(os.getenv("JOURNEYPULSE_API_KEY", "").strip())
    auth_env_required = os.getenv("JOURNEYPULSE_AUTH_REQUIRED", "false").strip().lower() == "true"
    auth_enforced = api_key_set or auth_env_required or user_count > 0
    providers = get_provider_status()
    return {
        "environment": os.getenv("JOURNEYPULSE_ENV", "development").strip().lower(),
        "local_demo_mode": not auth_enforced,
        "auth_configured": auth_enforced,
        "user_accounts_count": user_count,
        "rbac_roles": ["admin", "analyst", "viewer"],
        "cors_origins_configured": bool(os.getenv("JOURNEYPULSE_CORS_ORIGINS", "").strip()),
        "cors_origin_count": len(get_allowed_origins()),
        "max_upload_mb": round(MAX_UPLOAD_BYTES / (1024 * 1024), 2),
        "max_event_batch_size": MAX_EVENT_BATCH_SIZE,
        "external_email_dispatch_enabled": providers["email_provider_configured"],
        "external_sms_dispatch_enabled": providers["sms_provider_configured"],
        "pii_masked_in_api": os.getenv("JOURNEYPULSE_EXPOSE_RAW_PII", "false").strip().lower() != "true",
        "database_backend": "sqlite"
        if os.getenv("JOURNEYPULSE_DB_URL", "sqlite").startswith("sqlite")
        else "external_sql",
    }
