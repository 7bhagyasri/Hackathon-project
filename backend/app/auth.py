"""Authentication, signed session tokens, PBKDF2 password hashing, and RBAC helpers.

Local development demo mode runs without mandatory login when no user accounts
exist in SQLite and JOURNEYPULSE_API_KEY / JOURNEYPULSE_AUTH_REQUIRED are unset.
Once an admin account is bootstrapped via POST /api/auth/bootstrap (zero
hardcoded credentials), mutating and admin routes enforce Bearer session tokens
and role checks (admin, analyst, viewer).
"""

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from .database import get_db
from .models import UserAccount

VALID_ROLES = {"admin", "analyst", "viewer"}
TOKEN_TTL_SECONDS = 8 * 3600

# Ephemeral per-process CSPRNG secret when JOURNEYPULSE_SESSION_SECRET is not provided.
_PROCESS_SESSION_SECRET = secrets.token_bytes(32)


def _get_signing_key() -> bytes:
    env_secret = os.getenv("JOURNEYPULSE_SESSION_SECRET", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    return _PROCESS_SESSION_SECRET


@dataclass(frozen=True)
class ActorContext:
    """Represents the actor performing an API action (for RBAC and audit logging)."""

    actor_id: str
    role: str
    auth_mode: str


def hash_password(password: str, iterations: int = 260_000) -> str:
    """Hash a password with random salt using PBKDF2-HMAC-SHA256."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algo, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iter_str)
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def issue_session_token(username: str, role: str, ttl_seconds: int = TOKEN_TTL_SECONDS) -> str:
    """Create an HMAC-SHA256 signed stateless session token."""
    payload = {
        "sub": username,
        "role": role,
        "exp": int(time.time()) + ttl_seconds,
        "jti": secrets.token_hex(8),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_get_signing_key(), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def verify_session_token(token: str) -> Optional[dict]:
    """Verify signature and expiration of a signed session token."""
    try:
        b64_payload, provided_sig = token.strip().split(".", 1)
        expected_sig = hmac.new(
            _get_signing_key(), b64_payload.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            return None
        padded = b64_payload + "=" * (-len(b64_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        if not payload.get("sub") or payload.get("role") not in VALID_ROLES:
            return None
        return payload
    except Exception:
        return None


def get_actor_context(
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    x_actor_id: Optional[str] = Header(default=None, alias="X-Actor-Id"),
    db: Session = Depends(get_db),
) -> ActorContext:
    """Resolve current actor context via Bearer token, optional X-API-Key, or local demo mode."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        claims = verify_session_token(token)
        if claims is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session token.",
            )
        user = (
            db.query(UserAccount)
            .filter(UserAccount.username == claims["sub"], UserAccount.is_active.is_(True))
            .first()
        )
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive or missing.",
            )
        return ActorContext(actor_id=user.username, role=user.role, auth_mode="session_token")

    configured_key = os.getenv("JOURNEYPULSE_API_KEY", "").strip()
    if configured_key:
        if x_api_key and hmac.compare_digest(x_api_key.strip(), configured_key):
            actor = (x_actor_id or "api-key-operator").strip()[:64]
            return ActorContext(actor_id=actor, role="admin", auth_mode="api_key")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key or Bearer token.",
        )

    active_users = db.query(UserAccount).filter(UserAccount.is_active.is_(True)).count()
    force_auth = os.getenv("JOURNEYPULSE_AUTH_REQUIRED", "false").strip().lower() == "true"
    if active_users > 0 or force_auth:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Sign in via POST /api/auth/login.",
        )

    actor = (x_actor_id or "local-reviewer").strip()[:64]
    return ActorContext(actor_id=actor, role="local_demo_admin", auth_mode="local_demo_no_auth")


def require_roles(*allowed_roles: str):
    """Return a FastAPI dependency ensuring the actor holds one of the allowed roles."""

    def _guard(actor: ActorContext = Depends(get_actor_context)) -> ActorContext:
        if actor.role == "local_demo_admin":
            return actor
        if actor.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{actor.role}' lacks permission. Required: {', '.join(allowed_roles)}.",
            )
        return actor

    return _guard
