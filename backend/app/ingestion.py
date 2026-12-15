"""CSV validation, sessionization, feature extraction, and SQLite ingestion."""

from datetime import datetime
import io
import json
import logging
from typing import Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy.orm import Session

from .models import CustomerFeedback, CustomerSession, JourneyEvent

logger = logging.getLogger("journeypulse.ingestion")

REQUIRED_COLUMNS = {"customer_id", "timestamp", "event_type"}
SESSION_GAP_SECONDS = 1800  # 30 minutes inactivity split if session_id is missing


class CSVValidationError(ValueError):
    """Raised when uploaded CSV fails structural or type validation."""


def _safe_str(val, default: Optional[str] = None) -> Optional[str]:
    if pd.isna(val):
        return default
    s = str(val).strip()
    return s if s else default


def _safe_float(val, default: float = 0.0) -> float:
    if pd.isna(val) or str(val).strip() == "":
        return default
    return float(val)


def _safe_bool(val, default: bool = False) -> bool:
    if pd.isna(val):
        return default
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"true", "1", "yes", "y"}


def _parse_metadata(val) -> Dict:
    if pd.isna(val) or not str(val).strip():
        return {}
    raw = str(val).strip()
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"raw": parsed}
    except Exception:
        return {"raw": raw}


def validate_and_parse_csv(file_bytes: bytes) -> pd.DataFrame:
    """Validate CSV bytes and return a cleaned, chronologically sorted DataFrame."""
    if not file_bytes or not file_bytes.strip():
        raise CSVValidationError("Uploaded CSV file is empty.")

    try:
        text = file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CSVValidationError("CSV file must be UTF-8 encoded.") from exc

    try:
        df = pd.read_csv(io.StringIO(text))
    except Exception as exc:
        raise CSVValidationError(f"Unable to parse CSV format: {exc}") from exc

    if df.empty:
        raise CSVValidationError("CSV contains headers but zero event rows.")

    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = sorted(REQUIRED_COLUMNS - set(df.columns))
    if missing:
        raise CSVValidationError(
            f"Missing required column(s): {', '.join(missing)}. "
            f"Required columns are: customer_id, timestamp, event_type (optional: session_id, cart_value, error_code, feedback_text)."
        )

    # Drop completely blank rows
    df = df.dropna(how="all").copy()
    if df.empty:
        raise CSVValidationError("CSV contains no valid event rows.")

    # Validate customer_id & event_type presence
    if df["customer_id"].isna().any() or (df["customer_id"].astype(str).str.strip() == "").any():
        raise CSVValidationError("One or more rows have an empty 'customer_id'.")
    if df["event_type"].isna().any() or (df["event_type"].astype(str).str.strip() == "").any():
        raise CSVValidationError("One or more rows have an empty 'event_type'.")

    # Parse timestamps
    parsed_ts = pd.to_datetime(df["timestamp"], errors="coerce", utc=False)
    invalid_ts_count = int(parsed_ts.isna().sum())
    if invalid_ts_count > 0:
        raise CSVValidationError(
            f"Found {invalid_ts_count} row(s) with invalid 'timestamp' values. Expected ISO-8601 format (e.g. 2026-12-10T09:15:00)."
        )
    # Normalize timezone-aware timestamps to naive UTC-like local representation for SQLite consistency
    if getattr(parsed_ts.dt, "tz", None) is not None:
        parsed_ts = parsed_ts.dt.tz_convert("UTC").dt.tz_localize(None)
    df["parsed_timestamp"] = parsed_ts

    # Validate cart_value if present
    if "cart_value" in df.columns:
        numeric_cart = pd.to_numeric(df["cart_value"].fillna(0), errors="coerce")
        if numeric_cart.isna().any():
            raise CSVValidationError("Column 'cart_value' contains non-numeric values.")
        if (numeric_cart < 0).any():
            raise CSVValidationError("Column 'cart_value' cannot contain negative numbers.")
        df["cart_value"] = numeric_cart.astype(float)
    else:
        df["cart_value"] = 0.0

    # Derive session_id if missing or blank using customer_id + 30-minute inactivity gap
    if "session_id" not in df.columns:
        df["session_id"] = ""
    df["session_id"] = df["session_id"].fillna("").astype(str).str.strip()

    if (df["session_id"] == "").any():
        df = df.sort_values(["customer_id", "parsed_timestamp"]).reset_index(drop=True)
        derived_ids: List[str] = []
        last_customer = None
        last_ts = None
        session_counter = 0
        for _, row in df.iterrows():
            existing_sid = row["session_id"]
            if existing_sid:
                derived_ids.append(existing_sid)
                continue
            cust = str(row["customer_id"]).strip()
            ts = row["parsed_timestamp"]
            if cust != last_customer or last_ts is None or (ts - last_ts).total_seconds() > SESSION_GAP_SECONDS:
                session_counter += 1
            derived_ids.append(f"AUTO-{cust}-{session_counter:04d}")
            last_customer = cust
            last_ts = ts
        df["session_id"] = derived_ids

    df = df.sort_values(["session_id", "parsed_timestamp"]).reset_index(drop=True)
    return df


def ingest_dataframe(
    db: Session,
    df: pd.DataFrame,
    batch_name: str,
    replace_existing: bool = False,
    force_synthetic: Optional[bool] = None,
) -> Dict:
    """Sessionize events, compute session features, and persist into SQLite."""
    if replace_existing:
        # Delete in order or via ORM cascade
        for existing in db.query(CustomerSession).all():
            db.delete(existing)
        db.flush()

    sessions_touched = 0
    feedback_created = 0
    rows_ingested = len(df)
    batch_is_synthetic = False

    for session_key, group in df.groupby("session_id", sort=False):
        group = group.sort_values("parsed_timestamp")
        first_row = group.iloc[0]

        customer_id = _safe_str(first_row["customer_id"], "UNKNOWN")
        customer_name = _safe_str(first_row.get("customer_name")) if "customer_name" in group.columns else None
        customer_email = _safe_str(first_row.get("customer_email")) if "customer_email" in group.columns else None
        channel = _safe_str(first_row.get("channel"), "web") if "channel" in group.columns else "web"
        device = _safe_str(first_row.get("device"), "desktop") if "device" in group.columns else "desktop"

        if force_synthetic is not None:
            is_synthetic = force_synthetic
        elif "is_synthetic" in group.columns:
            is_synthetic = any(_safe_bool(v) for v in group["is_synthetic"].tolist())
        else:
            is_synthetic = False
        batch_is_synthetic = batch_is_synthetic or is_synthetic

        timestamps: List[datetime] = [ts.to_pydatetime() for ts in group["parsed_timestamp"]]
        started_at = timestamps[0]
        ended_at = timestamps[-1]
        duration_seconds = round(max(0.0, (ended_at - started_at).total_seconds()), 2)

        gaps = [
            (timestamps[i] - timestamps[i - 1]).total_seconds()
            for i in range(1, len(timestamps))
        ]
        max_time_gap = round(max(gaps), 2) if gaps else 0.0

        event_types = [str(et).strip().lower() for et in group["event_type"].tolist()]
        event_count = len(event_types)
        checkout_attempts = sum(1 for et in event_types if et in {"checkout_start", "payment_attempt"})
        payment_failures = sum(1 for et in event_types if et == "payment_failed")
        purchased = any(et == "purchase_complete" for et in event_types)

        # Peak cart value reflects the actual basket value at risk in the session
        cart_value = round(float(group["cart_value"].max()), 2)
        if purchased:
            purchase_status = "completed"
        elif cart_value > 0 or checkout_attempts > 0 or "add_to_cart" in event_types:
            purchase_status = "abandoned"
        else:
            purchase_status = "browsing_only"

        existing_session = (
            db.query(CustomerSession)
            .filter(CustomerSession.session_key == str(session_key))
            .first()
        )
        if existing_session:
            db.delete(existing_session)
            db.flush()

        session_obj = CustomerSession(
            session_key=str(session_key),
            customer_id=customer_id,
            customer_name=customer_name,
            customer_email=customer_email,
            channel=channel,
            device=device,
            started_at=started_at,
            ended_at=ended_at,
            duration_seconds=duration_seconds,
            event_count=event_count,
            max_time_gap_seconds=max_time_gap,
            checkout_attempts=checkout_attempts,
            payment_failures=payment_failures,
            cart_value=cart_value,
            purchased=purchased,
            purchase_status=purchase_status,
            event_sequence=json.dumps(event_types),
            is_synthetic=is_synthetic,
            source_batch=batch_name,
        )
        db.add(session_obj)
        db.flush()

        seen_feedback = set()
        for idx, (_, row) in enumerate(group.iterrows(), start=1):
            ev_uid = _safe_str(row.get("event_uid")) if "event_uid" in group.columns else None
            if not ev_uid:
                ev_uid = f"{session_key}-E{idx:02d}"
            ev_obj = JourneyEvent(
                session_id=session_obj.id,
                event_uid=ev_uid,
                timestamp=row["parsed_timestamp"].to_pydatetime(),
                event_type=str(row["event_type"]).strip().lower(),
                page=_safe_str(row.get("page"), "/") if "page" in group.columns else "/",
                product_name=_safe_str(row.get("product_name")) if "product_name" in group.columns else None,
                cart_value=round(_safe_float(row.get("cart_value"), 0.0), 2),
                error_code=_safe_str(row.get("error_code")) if "error_code" in group.columns else None,
                metadata_json=json.dumps(_parse_metadata(row.get("metadata"))) if "metadata" in group.columns else "{}",
            )
            db.add(ev_obj)

            if "feedback_text" in group.columns:
                fb_text = _safe_str(row.get("feedback_text"))
                if fb_text and fb_text not in seen_feedback:
                    seen_feedback.add(fb_text)
                    fb_obj = CustomerFeedback(
                        session_id=session_obj.id,
                        feedback_text=fb_text,
                        predicted_theme="pending_analysis",
                        confidence=0.0,
                        is_ambiguous=True,
                        model_disclosure="Pending NLP classification.",
                    )
                    db.add(fb_obj)
                    feedback_created += 1

        sessions_touched += 1

    db.commit()
    logger.info(
        "Ingested batch=%s rows=%d sessions=%d feedback=%d replace=%s",
        batch_name,
        rows_ingested,
        sessions_touched,
        feedback_created,
        replace_existing,
    )
    return {
        "batch_name": batch_name,
        "is_synthetic": batch_is_synthetic,
        "rows_ingested": rows_ingested,
        "sessions_created_or_updated": sessions_touched,
        "feedback_records_created": feedback_created,
        "replaced_existing": replace_existing,
    }
