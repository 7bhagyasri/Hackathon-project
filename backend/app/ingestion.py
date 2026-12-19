"""CSV validation, sessionization, feature extraction, and SQLite ingestion."""

from datetime import datetime, timezone
import io
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy.orm import Session

from .models import CustomerFeedback, CustomerSession, IngestionBatch, JourneyEvent
from .security import MAX_EVENT_BATCH_SIZE, sanitize_metadata

logger = logging.getLogger("journeypulse.ingestion")

REQUIRED_COLUMNS = {"customer_id", "timestamp", "event_type"}
OPTIONAL_COLUMNS = [
    "session_id",
    "event_uid",
    "customer_name",
    "customer_email",
    "channel",
    "device",
    "page",
    "product_name",
    "cart_value",
    "error_code",
    "feedback_text",
    "is_synthetic",
    "metadata",
]
ALLOWED_EVENT_TYPES = sorted(
    {
        "page_view",
        "search",
        "product_view",
        "product_compare",
        "recommendation_click",
        "faq_delivery_check",
        "add_to_cart",
        "remove_from_cart",
        "cart_view",
        "checkout_start",
        "shipping_info",
        "payment_attempt",
        "payment_failed",
        "purchase_complete",
        "support_chat",
        "exit_intent",
        "custom_event",
    }
)
ALLOWED_EVENT_TYPE_SET = set(ALLOWED_EVENT_TYPES)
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
    source_type: str = "csv_upload",
) -> Dict:
    """Sessionize events, compute session features, and persist into SQLite."""
    if replace_existing:
        # Delete in order or via ORM cascade
        for existing in db.query(CustomerSession).all():
            db.delete(existing)
        db.flush()

    existing_uids = {row[0] for row in db.query(JourneyEvent.event_uid).all()}
    sessions_touched = 0
    feedback_created = 0
    rows_ingested = len(df)
    rows_inserted = 0
    duplicates_skipped = 0
    batch_is_synthetic = False

    # Collect incoming session keys in chunks to stay well below SQLite's bind parameter limit
    incoming_keys = [str(k) for k in df["session_id"].unique().tolist()]
    if not replace_existing and incoming_keys:
        for i in range(0, len(incoming_keys), 500):
            chunk = incoming_keys[i : i + 500]
            replaced_sessions = (
                db.query(CustomerSession)
                .filter(CustomerSession.session_key.in_(chunk))
                .all()
            )
            for rs in replaced_sessions:
                for ev in rs.events:
                    existing_uids.discard(ev.event_uid)
                db.delete(rs)
        db.flush()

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
        session_dupes = 0
        for idx, (_, row) in enumerate(group.iterrows(), start=1):
            ev_uid = _safe_str(row.get("event_uid")) if "event_uid" in group.columns else None
            if not ev_uid:
                ev_uid = f"{session_key}-E{idx:02d}"
            if ev_uid in existing_uids:
                duplicates_skipped += 1
                session_dupes += 1
                continue
            existing_uids.add(ev_uid)
            raw_meta = _parse_metadata(row.get("metadata")) if "metadata" in group.columns else {}
            ev_obj = JourneyEvent(
                session_id=session_obj.id,
                event_uid=ev_uid,
                timestamp=row["parsed_timestamp"].to_pydatetime(),
                event_type=str(row["event_type"]).strip().lower(),
                page=_safe_str(row.get("page"), "/") if "page" in group.columns else "/",
                product_name=_safe_str(row.get("product_name")) if "product_name" in group.columns else None,
                cart_value=round(_safe_float(row.get("cart_value"), 0.0), 2),
                error_code=_safe_str(row.get("error_code")) if "error_code" in group.columns else None,
                metadata_json=json.dumps(sanitize_metadata(raw_meta)),
            )
            db.add(ev_obj)
            rows_inserted += 1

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

        db.flush()
        if session_dupes > 0:
            actual_events = (
                db.query(JourneyEvent)
                .filter(JourneyEvent.session_id == session_obj.id)
                .order_by(JourneyEvent.timestamp.asc(), JourneyEvent.id.asc())
                .all()
            )
            if not actual_events:
                db.delete(session_obj)
                db.flush()
                continue
            _recompute_session_summary(session_obj, actual_events)

        sessions_touched += 1

    db.add(
        IngestionBatch(
            batch_name=batch_name,
            source_type=source_type,
            is_synthetic=batch_is_synthetic,
            rows_received=rows_ingested,
            rows_inserted=rows_inserted,
            duplicates_skipped=duplicates_skipped,
            rows_rejected=0,
            sessions_touched=sessions_touched,
        )
    )
    db.commit()
    logger.info(
        "Ingested batch=%s rows=%d inserted=%d dupes=%d sessions=%d feedback=%d replace=%s",
        batch_name,
        rows_ingested,
        rows_inserted,
        duplicates_skipped,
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


def _parse_tz_aware_utc(raw_ts: str) -> datetime:
    """Parse an ISO-8601 timestamp requiring timezone awareness, normalized to naive UTC."""
    cleaned = str(raw_ts).strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(
            "Invalid timestamp format. Expected ISO-8601 with timezone (e.g. 2026-12-19T10:00:00Z)."
        ) from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(
            "Timestamp must be timezone-aware (include 'Z' or UTC offset like '+00:00')."
        )
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def _recompute_session_summary(session_obj: CustomerSession, events: List[JourneyEvent]) -> None:
    """Recompute aggregate session metrics from persisted chronological events."""
    if not events:
        return
    events_sorted = sorted(events, key=lambda e: (e.timestamp, e.id or 0))
    timestamps = [e.timestamp for e in events_sorted]
    event_types = [e.event_type for e in events_sorted]

    session_obj.started_at = timestamps[0]
    session_obj.ended_at = timestamps[-1]
    session_obj.duration_seconds = round(max(0.0, (timestamps[-1] - timestamps[0]).total_seconds()), 2)
    gaps = [(timestamps[i] - timestamps[i - 1]).total_seconds() for i in range(1, len(timestamps))]
    session_obj.max_time_gap_seconds = round(max(gaps), 2) if gaps else 0.0
    session_obj.event_count = len(event_types)
    session_obj.checkout_attempts = sum(1 for et in event_types if et in {"checkout_start", "payment_attempt"})
    session_obj.payment_failures = sum(1 for et in event_types if et == "payment_failed")
    session_obj.purchased = any(et == "purchase_complete" for et in event_types)
    session_obj.cart_value = round(max((float(e.cart_value or 0.0) for e in events_sorted), default=0.0), 2)
    if session_obj.purchased:
        session_obj.purchase_status = "completed"
    elif session_obj.cart_value > 0 or session_obj.checkout_attempts > 0 or "add_to_cart" in event_types:
        session_obj.purchase_status = "abandoned"
    else:
        session_obj.purchase_status = "browsing_only"
    session_obj.event_sequence = json.dumps(event_types)


def ingest_api_events(
    db: Session,
    items: List[Dict[str, Any]],
    batch_name: str = "api_events",
) -> Dict:
    """Idempotently ingest a validated batch of journey events via POST /api/events."""
    if len(items) > MAX_EVENT_BATCH_SIZE:
        raise CSVValidationError(
            f"Batch size {len(items)} exceeds maximum allowed limit of {MAX_EVENT_BATCH_SIZE} events."
        )

    existing_uids = {row[0] for row in db.query(JourneyEvent.event_uid).all()}
    seen_in_batch = set()

    inserted = 0
    skipped_duplicates = 0
    rejections: List[Dict[str, Any]] = []
    touched_sessions: Dict[str, CustomerSession] = {}
    batch_has_synthetic = False

    for idx, item in enumerate(items):
        ev_uid = str(item.get("event_uid", "")).strip()
        session_key = str(item.get("session_key", "")).strip()
        customer_id = str(item.get("customer_id", "")).strip()
        ev_type = str(item.get("event_type", "")).strip().lower()

        if not ev_uid or not session_key or not customer_id:
            rejections.append(
                {
                    "index": idx,
                    "event_uid": ev_uid or None,
                    "reason": "event_uid, session_key, and customer_id are required.",
                }
            )
            continue

        if ev_type not in ALLOWED_EVENT_TYPE_SET:
            rejections.append(
                {
                    "index": idx,
                    "event_uid": ev_uid,
                    "reason": f"Unsupported event_type '{ev_type}'. Allowed: {', '.join(ALLOWED_EVENT_TYPES)}.",
                }
            )
            continue

        try:
            cart_val = float(item.get("cart_value", 0.0) or 0.0)
            if cart_val < 0:
                raise ValueError("cart_value cannot be negative.")
        except (TypeError, ValueError) as exc:
            rejections.append({"index": idx, "event_uid": ev_uid, "reason": str(exc)})
            continue

        try:
            ts_utc = _parse_tz_aware_utc(item.get("timestamp", ""))
        except ValueError as exc:
            rejections.append({"index": idx, "event_uid": ev_uid, "reason": str(exc)})
            continue

        # Idempotency check across DB and within the same batch
        if ev_uid in existing_uids or ev_uid in seen_in_batch:
            skipped_duplicates += 1
            continue

        session_obj = touched_sessions.get(session_key)
        if session_obj is None:
            session_obj = (
                db.query(CustomerSession)
                .filter(CustomerSession.session_key == session_key)
                .first()
            )
        if session_obj is None:
            session_obj = CustomerSession(
                session_key=session_key,
                customer_id=customer_id,
                channel=str(item.get("channel") or "web").strip()[:40],
                device=str(item.get("device") or "desktop").strip()[:40],
                started_at=ts_utc,
                ended_at=ts_utc,
                duration_seconds=0.0,
                event_count=0,
                max_time_gap_seconds=0.0,
                checkout_attempts=0,
                payment_failures=0,
                cart_value=0.0,
                purchased=False,
                purchase_status="browsing_only",
                event_sequence="[]",
                is_synthetic=bool(item.get("is_synthetic", False)),
                source_batch=batch_name,
            )
            db.add(session_obj)
            db.flush()
        elif item.get("is_synthetic"):
            session_obj.is_synthetic = True

        touched_sessions[session_key] = session_obj
        batch_has_synthetic = batch_has_synthetic or bool(item.get("is_synthetic", False))

        meta = sanitize_metadata(item.get("metadata"))
        product_category = item.get("product_category")
        if product_category:
            meta.setdefault("product_category", str(product_category).strip()[:80])

        ev_obj = JourneyEvent(
            session_id=session_obj.id,
            event_uid=ev_uid,
            timestamp=ts_utc,
            event_type=ev_type,
            page=(str(item.get("page") or "/").strip() or "/")[:120],
            product_name=str(item["product_name"]).strip()[:160] if item.get("product_name") else None,
            cart_value=round(cart_val, 2),
            error_code=str(item["error_code"]).strip()[:64] if item.get("error_code") else None,
            metadata_json=json.dumps(meta),
        )
        db.add(ev_obj)
        seen_in_batch.add(ev_uid)
        existing_uids.add(ev_uid)
        inserted += 1

    db.flush()

    for sess in touched_sessions.values():
        all_events = (
            db.query(JourneyEvent)
            .filter(JourneyEvent.session_id == sess.id)
            .order_by(JourneyEvent.timestamp.asc(), JourneyEvent.id.asc())
            .all()
        )
        _recompute_session_summary(sess, all_events)

    db.add(
        IngestionBatch(
            batch_name=batch_name,
            source_type="api_events",
            is_synthetic=batch_has_synthetic,
            rows_received=len(items),
            rows_inserted=inserted,
            duplicates_skipped=skipped_duplicates,
            rows_rejected=len(rejections),
            sessions_touched=len(touched_sessions),
        )
    )
    db.commit()
    logger.info(
        "API events ingested batch=%s received=%d inserted=%d dupes=%d rejected=%d sessions=%d",
        batch_name,
        len(items),
        inserted,
        skipped_duplicates,
        len(rejections),
        len(touched_sessions),
    )
    return {
        "batch_name": batch_name,
        "received": len(items),
        "inserted": inserted,
        "skipped_duplicates": skipped_duplicates,
        "rejected": len(rejections),
        "sessions_touched": len(touched_sessions),
        "rejections": rejections,
    }
