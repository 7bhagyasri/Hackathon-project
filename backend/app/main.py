"""FastAPI application and REST endpoints for JourneyPulse AI."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import logging
import os
from typing import Dict, List, Optional, Union

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from .assistant_engine import generate_assistant_reply
from .auth import (
    ActorContext,
    get_actor_context,
    hash_password,
    issue_session_token,
    require_roles,
    verify_password,
    verify_session_token,
)
from .database import get_db, init_db
from .demo_data import ensure_sample_csv
from .dispatch_engine import DispatchConfigError, DispatchPolicyError, dispatch_recovery_message
from .friction_engine import RISK_LABEL, analyze_session_friction, extract_shipping_fee
from .ingestion import (
    ALLOWED_EVENT_TYPES,
    CSVValidationError,
    OPTIONAL_COLUMNS,
    REQUIRED_COLUMNS,
    _parse_tz_aware_utc,
    ingest_api_events,
    ingest_dataframe,
    validate_and_parse_csv,
)
from .models import (
    AuditEvent,
    CustomerFeedback,
    CustomerSession,
    FrictionFinding,
    IngestionBatch,
    JourneyEvent,
    RecoveryAction,
    SuppressionEntry,
    UserAccount,
)
from .nlp_engine import (
    NLP_MODEL_DISCLOSURE,
    classify_feedback,
    detect_feedback_language,
    evaluate_feedback_classifier,
)
from .payment_risk_pipeline import HistoricalEvalError, evaluate_payment_risk_on_historical_csv
from .recovery_engine import generate_recovery_recommendation
from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    AssistantRequest,
    AssistantResponse,
    AuditEventOut,
    AuthBootstrapRequest,
    AuthLoginRequest,
    AuthMeResponse,
    AuthTokenResponse,
    CreateUserRequest,
    DashboardResponse,
    DispatchRequest,
    DispatchResponse,
    EventBatchRequest,
    EventIngestItem,
    EventIngestResponse,
    EventOut,
    FeedbackOut,
    FrictionCategoryCount,
    FrictionOut,
    FunnelStage,
    IngestionBatchOut,
    NlpEvaluationResponse,
    PaymentEvalResponse,
    PrivacyMaskResponse,
    RecentEventOut,
    RecentEventsResponse,
    RecoveryOut,
    RecoveryUpdateRequest,
    ReportSummaryOut,
    SessionDetailOut,
    SessionSummaryOut,
    SimulatorCompareRequest,
    SimulatorCompareResponse,
    SuppressionCreateRequest,
    SuppressionEntryOut,
    SystemStatusResponse,
    SystemicFixOut,
    UploadResponse,
    UserAccountOut,
)
from .security import get_allowed_origins, mask_email, mask_name, safe_runtime_config, validate_csv_upload_meta
from .simulator_engine import DEFAULT_INTERVENTIONS, compare_recovery_scenarios

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("journeypulse.api")

CATEGORY_LABELS = {
    "payment_friction": "Payment Friction",
    "delivery_uncertainty": "Delivery Uncertainty",
    "poor_recommendation": "Poor Recommendations",
    "product_uncertainty": "Product Uncertainty",
    "checkout_abandonment": "Checkout Abandonment",
    "none": "No Blocking Friction",
}

CART_RISK_LABEL = (
    "Estimated Cart Value at Risk (sum of peak basket values across unpurchased "
    "sessions with friction; heuristic business estimate, not guaranteed recoverable revenue)"
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    ensure_sample_csv(150)
    logger.info("JourneyPulse AI database initialized and sample synthetic CSV ready.")
    yield


app = FastAPI(
    title="JourneyPulse AI 2.0 API",
    description="Explainable Customer Experience Friction Detection & Recovery Decision-Support Platform",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key", "X-Actor-Id"],
)


def _loads_json(raw: Optional[str], fallback):
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _to_feedback_out(fb: CustomerFeedback) -> FeedbackOut:
    return FeedbackOut(
        id=fb.id,
        feedback_text=fb.feedback_text,
        predicted_theme=fb.predicted_theme,
        confidence=fb.confidence,
        is_ambiguous=fb.is_ambiguous,
        language=detect_feedback_language(fb.feedback_text) if fb.feedback_text else "unknown",
        model_disclosure=fb.model_disclosure,
    )


def _to_friction_out(finding: FrictionFinding, sess: CustomerSession) -> FrictionOut:
    return FrictionOut(
        id=finding.id,
        session_id=sess.id,
        session_key=sess.session_key,
        customer_id=sess.customer_id,
        customer_name=_safe_display_name(sess.customer_name),
        cart_value=sess.cart_value,
        purchase_status=sess.purchase_status,
        is_synthetic=sess.is_synthetic,
        primary_category=finding.primary_category,
        detected_categories=_loads_json(finding.detected_categories_json, []),
        risk_score=finding.risk_score,
        risk_level=finding.risk_level,
        risk_label=finding.risk_label,
        score_breakdown=_loads_json(finding.score_breakdown_json, []),
        causal_hypotheses=_loads_json(finding.causal_hypotheses_json, []),
        prefix_trajectory=_loads_json(finding.prefix_predictions_json, []),
        likely_root_cause=finding.likely_root_cause,
        explanation=finding.explanation,
        evidence=_loads_json(finding.evidence_json, []),
        feedback_items=[_to_feedback_out(fb) for fb in sess.feedback_items],
        analyzed_at=finding.analyzed_at,
    )


def _safe_display_email(email: Optional[str]) -> Optional[str]:
    if not email:
        return None
    if os.getenv("JOURNEYPULSE_EXPOSE_RAW_PII", "false").strip().lower() == "true":
        return email
    return mask_email(email)


def _safe_display_name(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    if os.getenv("JOURNEYPULSE_EXPOSE_RAW_PII", "false").strip().lower() == "true":
        return name
    return mask_name(name)


def _to_recovery_out(rec: RecoveryAction, sess: CustomerSession) -> RecoveryOut:
    risk_score = sess.friction_finding.risk_score if sess.friction_finding else 0
    risk_level = sess.friction_finding.risk_level if sess.friction_finding else "low"
    return RecoveryOut(
        id=rec.id,
        session_id=sess.id,
        session_key=sess.session_key,
        customer_id=sess.customer_id,
        customer_name=_safe_display_name(sess.customer_name),
        customer_email=_safe_display_email(sess.customer_email),
        cart_value=sess.cart_value,
        risk_score=risk_score,
        risk_level=risk_level,
        friction_category=rec.friction_category,
        priority=rec.priority,
        intervention_type=rec.intervention_type,
        suggested_next_action=rec.suggested_next_action,
        message_subject=rec.message_subject,
        message_draft=rec.message_draft,
        estimated_incentive_cost=rec.estimated_incentive_cost or 0.0,
        estimated_net_margin_protected=rec.estimated_net_margin_protected or 0.0,
        recommended_alternatives=_loads_json(rec.recommended_alternatives_json, []),
        delivery_channel=rec.delivery_channel or "email",
        customer_consent_verified=bool(rec.customer_consent_verified),
        status=rec.status,
        edited_by_user=rec.edited_by_user,
        updated_at=rec.updated_at,
    )


def _build_systemic_fixes(sessions: List[CustomerSession]) -> List[SystemicFixOut]:
    """Aggregate site-wide structural fixes across pages, products, and gateway error codes."""
    page_stats: Dict[str, Dict] = {}
    product_stats: Dict[str, Dict] = {}
    error_stats: Dict[str, Dict] = {}

    for s in sessions:
        finding = s.friction_finding
        if s.purchased or not finding or finding.primary_category == "none":
            continue

        events_sorted = sorted(s.events, key=lambda e: e.timestamp)
        last_page = events_sorted[-1].page if events_sorted else "/"
        # Prefer checkout/shipping/cart page over generic exit page
        for ev in reversed(events_sorted):
            if ev.event_type in {"shipping_info", "payment_failed", "checkout_start", "product_compare", "recommendation_click"}:
                last_page = ev.page or last_page
                break

        fee = extract_shipping_fee(events_sorted)
        p_entry = page_stats.setdefault(last_page, {"count": 0, "cart": 0.0, "fees": []})
        p_entry["count"] += 1
        p_entry["cart"] += s.cart_value
        if fee > 0:
            p_entry["fees"].append(fee)

        prod = next((ev.product_name for ev in reversed(events_sorted) if ev.product_name), None)
        if prod and finding.primary_category in {"product_uncertainty", "poor_recommendation"}:
            pr_entry = product_stats.setdefault(prod, {"count": 0, "cart": 0.0, "cats": {}})
            pr_entry["count"] += 1
            pr_entry["cart"] += s.cart_value
            pr_entry["cats"][finding.primary_category] = pr_entry["cats"].get(finding.primary_category, 0) + 1

        for ev in events_sorted:
            if ev.error_code:
                er_entry = error_stats.setdefault(ev.error_code, {"count": 0, "cart": 0.0, "sessions": set()})
                if s.id not in er_entry["sessions"]:
                    er_entry["sessions"].add(s.id)
                    er_entry["count"] += 1
                    er_entry["cart"] += s.cart_value

    fixes: List[SystemicFixOut] = []

    if page_stats:
        top_page, p_data = max(page_stats.items(), key=lambda kv: (kv[1]["count"], kv[1]["cart"]))
        avg_fee = round(sum(p_data["fees"]) / len(p_data["fees"]), 2) if p_data["fees"] else 0.0
        fixes.append(
            SystemicFixOut(
                dimension="Page / Funnel Step",
                target=top_page,
                affected_sessions=p_data["count"],
                estimated_cart_value_at_risk=round(p_data["cart"], 2),
                primary_issue=(
                    f"{p_data['count']} drop-offs; avg surprise shipping fee ${avg_fee:.2f}"
                    if avg_fee > 0
                    else f"{p_data['count']} abandoned sessions peaked at {top_page}"
                ),
                recommended_fix=(
                    "Show pin-code shipping estimator earlier on product/cart pages and surface free-shipping threshold."
                    if "/shipping" in top_page or avg_fee > 0
                    else f"Streamline UX friction and add inline help on {top_page}."
                ),
            )
        )

    if product_stats:
        top_prod, pr_data = max(product_stats.items(), key=lambda kv: (kv[1]["count"], kv[1]["cart"]))
        top_cat = max(pr_data["cats"].items(), key=lambda kv: kv[1])[0]
        fixes.append(
            SystemicFixOut(
                dimension="Product Catalog",
                target=top_prod,
                affected_sessions=pr_data["count"],
                estimated_cart_value_at_risk=round(pr_data["cart"], 2),
                primary_issue=f"Highest {top_cat.replace('_', ' ')} rate ({pr_data['count']} lost sessions)",
                recommended_fix=(
                    "Retrain search/carousel similarity ranking for this SKU."
                    if top_cat == "poor_recommendation"
                    else "Add clear compatibility table, battery/sizing specs, and side-by-side comparison badge."
                ),
            )
        )

    if error_stats:
        top_err, er_data = max(error_stats.items(), key=lambda kv: (kv[1]["count"], kv[1]["cart"]))
        fixes.append(
            SystemicFixOut(
                dimension="Payment Gateway Error",
                target=top_err,
                affected_sessions=er_data["count"],
                estimated_cart_value_at_risk=round(er_data["cart"], 2),
                primary_issue=f"Blocked {er_data['count']} checkout session(s) with code {top_err}",
                recommended_fix=f"Enable automatic fallback to UPI/wallet when '{top_err}' occurs and alert payment ops.",
            )
        )

    return fixes


@app.post("/api/data/upload", response_model=UploadResponse, status_code=status.HTTP_200_OK)
async def upload_journey_data(
    file: Optional[UploadFile] = File(default=None),
    demo: bool = Query(default=False, description="Load built-in synthetic demo dataset"),
    replace: bool = Query(default=False, description="Replace existing sessions before ingesting"),
    actor: ActorContext = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
):
    """Ingest customer journey CSV data or load the clearly labelled synthetic demo CSV."""
    if demo:
        csv_path = ensure_sample_csv(150)
        file_bytes = csv_path.read_bytes()
        batch_name = "synthetic_demo_150"
        force_synthetic = True
        source_type = "synthetic_demo"
    else:
        if file is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide a CSV file in multipart field 'file' or pass ?demo=true.",
            )
        file_bytes = await file.read()
        try:
            validate_csv_upload_meta(file.filename, len(file_bytes))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        batch_name = file.filename or "uploaded_csv"
        force_synthetic = None
        source_type = "csv_upload"

    try:
        df = validate_and_parse_csv(file_bytes)
    except CSVValidationError as exc:
        logger.warning("CSV validation failed for batch=%s: %s", batch_name, exc)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    summary = ingest_dataframe(
        db=db,
        df=df,
        batch_name=batch_name,
        replace_existing=replace,
        force_synthetic=force_synthetic,
        source_type=source_type,
    )
    return UploadResponse(
        message="Journey events validated, sessionized, and persisted to SQLite.",
        **summary,
    )


@app.post("/api/analyze", response_model=AnalyzeResponse)
def run_analysis(
    payload: Optional[AnalyzeRequest] = None,
    actor: ActorContext = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
):
    """Run hybrid NLP + behavioural friction analysis, prefix prediction, and margin-aware recovery."""
    reanalyze_all = payload.reanalyze_all if payload else True
    sessions = (
        db.query(CustomerSession)
        .options(
            joinedload(CustomerSession.events),
            joinedload(CustomerSession.feedback_items),
            joinedload(CustomerSession.friction_finding),
            joinedload(CustomerSession.recovery_action),
        )
        .all()
    )
    if not sessions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No sessions found in database. Upload a CSV or load the synthetic demo dataset first.",
        )

    analyzed_count = 0
    friction_detected = 0
    high_risk_count = 0
    recovery_count = 0
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    for sess in sessions:
        if not reanalyze_all and sess.friction_finding is not None:
            continue

        for fb in sess.feedback_items:
            nlp_res = classify_feedback(fb.feedback_text)
            fb.predicted_theme = nlp_res["predicted_theme"]
            fb.confidence = nlp_res["confidence"]
            fb.is_ambiguous = nlp_res["is_ambiguous"]
            fb.model_disclosure = nlp_res["model_disclosure"]

        res = analyze_session_friction(sess, sess.events, sess.feedback_items)

        finding = sess.friction_finding
        if finding is None:
            finding = FrictionFinding(session_id=sess.id)
            db.add(finding)

        finding.primary_category = res["primary_category"]
        finding.detected_categories_json = json.dumps(res["detected_categories"])
        finding.risk_score = res["risk_score"]
        finding.risk_level = res["risk_level"]
        finding.risk_label = res["risk_label"]
        finding.score_breakdown_json = json.dumps(res["score_breakdown"])
        finding.causal_hypotheses_json = json.dumps(res["causal_hypotheses"])
        finding.prefix_predictions_json = json.dumps(res["prefix_trajectory"])
        finding.likely_root_cause = res["likely_root_cause"]
        finding.explanation = res["explanation"]
        finding.evidence_json = json.dumps(res["evidence"])
        finding.analyzed_at = now

        rec_data = generate_recovery_recommendation(sess, sess.events, sess.feedback_items, res)
        rec = sess.recovery_action
        if rec is None:
            rec = RecoveryAction(session_id=sess.id, status="draft", edited_by_user=False)
            db.add(rec)

        if not rec.edited_by_user:
            rec.friction_category = rec_data["friction_category"]
            rec.priority = rec_data["priority"]
            rec.intervention_type = rec_data["intervention_type"]
            rec.suggested_next_action = rec_data["suggested_next_action"]
            rec.message_subject = rec_data["message_subject"]
            rec.message_draft = rec_data["message_draft"]
            rec.estimated_incentive_cost = rec_data["estimated_incentive_cost"]
            rec.estimated_net_margin_protected = rec_data["estimated_net_margin_protected"]
            rec.recommended_alternatives_json = json.dumps(rec_data["recommended_alternatives"])
            rec.updated_at = now
            recovery_count += 1

        analyzed_count += 1
        if res["primary_category"] != "none":
            friction_detected += 1
        if res["risk_score"] >= 60:
            high_risk_count += 1

    db.commit()
    logger.info(
        "Analysis complete: analyzed=%d friction=%d high_risk=%d recovery=%d",
        analyzed_count,
        friction_detected,
        high_risk_count,
        recovery_count,
    )
    return AnalyzeResponse(
        message="Analysis pipeline completed and findings persisted.",
        sessions_analyzed=analyzed_count,
        friction_detected_count=friction_detected,
        high_risk_count=high_risk_count,
        recovery_actions_generated=recovery_count,
        nlp_model_disclosure=NLP_MODEL_DISCLOSURE,
    )


@app.get("/api/dashboard", response_model=DashboardResponse)
def get_dashboard(
    actor: ActorContext = Depends(require_roles("admin", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """Return aggregated executive metrics, funnel analytics, systemic fixes, and friction distribution."""
    sessions = (
        db.query(CustomerSession)
        .options(
            joinedload(CustomerSession.events),
            joinedload(CustomerSession.friction_finding),
            joinedload(CustomerSession.recovery_action),
        )
        .all()
    )
    total = len(sessions)
    completed = sum(1 for s in sessions if s.purchase_status == "completed")
    abandoned = sum(1 for s in sessions if s.purchase_status == "abandoned")
    browsing_only = sum(1 for s in sessions if s.purchase_status == "browsing_only")
    synthetic_count = sum(1 for s in sessions if s.is_synthetic)
    real_count = total - synthetic_count

    findings = [s.friction_finding for s in sessions if s.friction_finding is not None]
    high_risk = sum(1 for f in findings if f.risk_score >= 60)
    avg_risk = round(sum(f.risk_score for f in findings) / len(findings), 1) if findings else 0.0

    cart_at_risk = round(
        sum(s.cart_value for s in sessions if not s.purchased and s.cart_value > 0),
        2,
    )
    net_margin_protected = round(
        sum(
            (s.recovery_action.estimated_net_margin_protected or 0.0)
            for s in sessions
            if s.recovery_action is not None and not s.purchased
        ),
        2,
    )

    cat_map: Dict[str, Dict] = {
        k: {"category": k, "label": label, "count": 0, "estimated_cart_value_at_risk": 0.0}
        for k, label in CATEGORY_LABELS.items()
    }

    for s in sessions:
        cat = s.friction_finding.primary_category if s.friction_finding else "none"
        if cat not in cat_map:
            cat_map[cat] = {"category": cat, "label": cat, "count": 0, "estimated_cart_value_at_risk": 0.0}
        cat_map[cat]["count"] += 1
        if not s.purchased:
            cat_map[cat]["estimated_cart_value_at_risk"] = round(
                cat_map[cat]["estimated_cart_value_at_risk"] + s.cart_value, 2
            )

    friction_dist = sorted(
        (FrictionCategoryCount(**v) for v in cat_map.values() if v["count"] > 0),
        key=lambda x: x.count,
        reverse=True,
    )

    added_cart = reached_checkout = attempted_payment = purchased_count = 0
    for s in sessions:
        ev_set = {e.event_type for e in s.events}
        if "add_to_cart" in ev_set or s.cart_value > 0:
            added_cart += 1
        if "checkout_start" in ev_set or s.checkout_attempts > 0:
            reached_checkout += 1
        if "payment_attempt" in ev_set or s.payment_failures > 0 or s.purchased:
            attempted_payment += 1
        if s.purchased:
            purchased_count += 1

    raw_stages = [
        ("All Sessions", total),
        ("Added to Cart", added_cart),
        ("Started Checkout", reached_checkout),
        ("Attempted Payment", attempted_payment),
        ("Completed Purchase", purchased_count),
    ]
    funnel: List[FunnelStage] = []
    prev = None
    for stage_name, cnt in raw_stages:
        pct = 100.0 if (prev is None and total > 0) else (0.0 if not prev else round((cnt / prev) * 100.0, 1))
        funnel.append(FunnelStage(stage=stage_name, count=cnt, conversion_from_previous_pct=pct))
        prev = cnt

    return DashboardResponse(
        total_sessions=total,
        completed_sessions=completed,
        abandoned_sessions=abandoned,
        browsing_only_sessions=browsing_only,
        high_risk_sessions=high_risk,
        average_risk_score=avg_risk,
        estimated_cart_value_at_risk=cart_at_risk,
        estimated_net_margin_protected=net_margin_protected,
        cart_value_at_risk_label=CART_RISK_LABEL,
        synthetic_session_count=synthetic_count,
        real_session_count=real_count,
        friction_distribution=friction_dist,
        funnel=funnel,
        systemic_fixes=_build_systemic_fixes(sessions),
        nlp_model_disclosure=NLP_MODEL_DISCLOSURE,
        risk_score_disclosure=RISK_LABEL,
    )


@app.get("/api/sessions", response_model=List[SessionSummaryOut])
def list_sessions(
    search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    friction_category: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
    actor: ActorContext = Depends(require_roles("admin", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """Search and filter customer sessions."""
    sessions = (
        db.query(CustomerSession)
        .options(joinedload(CustomerSession.friction_finding))
        .order_by(CustomerSession.started_at.desc())
        .all()
    )

    results: List[SessionSummaryOut] = []
    q = search.strip().lower() if search else None

    for s in sessions:
        finding = s.friction_finding
        if status_filter and s.purchase_status != status_filter:
            continue
        if friction_category and (finding is None or finding.primary_category != friction_category):
            continue
        if risk_level and (finding is None or finding.risk_level != risk_level):
            continue
        if q:
            haystack = " ".join(
                [s.session_key or "", s.customer_id or "", s.customer_name or "", s.channel or ""]
            ).lower()
            if q not in haystack:
                continue

        results.append(
            SessionSummaryOut(
                id=s.id,
                session_key=s.session_key,
                customer_id=s.customer_id,
                customer_name=_safe_display_name(s.customer_name),
                customer_email=_safe_display_email(s.customer_email),
                channel=s.channel,
                device=s.device,
                started_at=s.started_at,
                ended_at=s.ended_at,
                duration_seconds=s.duration_seconds,
                event_count=s.event_count,
                max_time_gap_seconds=s.max_time_gap_seconds,
                checkout_attempts=s.checkout_attempts,
                payment_failures=s.payment_failures,
                cart_value=s.cart_value,
                purchased=s.purchased,
                purchase_status=s.purchase_status,
                is_synthetic=s.is_synthetic,
                source_batch=s.source_batch,
                primary_friction=finding.primary_category if finding else None,
                risk_score=finding.risk_score if finding else None,
                risk_level=finding.risk_level if finding else None,
            )
        )
        if len(results) >= limit:
            break

    return results


@app.get("/api/sessions/{session_ref}", response_model=SessionDetailOut)
def get_session_detail(
    session_ref: str,
    actor: ActorContext = Depends(require_roles("admin", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """Retrieve full chronological event timeline, feedback, friction finding, and recovery draft."""
    query = db.query(CustomerSession).options(
        joinedload(CustomerSession.events),
        joinedload(CustomerSession.feedback_items),
        joinedload(CustomerSession.friction_finding),
        joinedload(CustomerSession.recovery_action),
    )
    sess = (
        query.filter(CustomerSession.id == int(session_ref)).first()
        if session_ref.isdigit()
        else None
    ) or query.filter(CustomerSession.session_key == session_ref).first()

    if sess is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_ref}' not found.",
        )

    finding = sess.friction_finding
    rec = sess.recovery_action

    return SessionDetailOut(
        id=sess.id,
        session_key=sess.session_key,
        customer_id=sess.customer_id,
        customer_name=_safe_display_name(sess.customer_name),
        customer_email=_safe_display_email(sess.customer_email),
        channel=sess.channel,
        device=sess.device,
        started_at=sess.started_at,
        ended_at=sess.ended_at,
        duration_seconds=sess.duration_seconds,
        event_count=sess.event_count,
        max_time_gap_seconds=sess.max_time_gap_seconds,
        checkout_attempts=sess.checkout_attempts,
        payment_failures=sess.payment_failures,
        cart_value=sess.cart_value,
        purchased=sess.purchased,
        purchase_status=sess.purchase_status,
        is_synthetic=sess.is_synthetic,
        source_batch=sess.source_batch,
        primary_friction=finding.primary_category if finding else None,
        risk_score=finding.risk_score if finding else None,
        risk_level=finding.risk_level if finding else None,
        event_sequence=_loads_json(sess.event_sequence, []),
        events=[
            EventOut(
                id=ev.id,
                event_uid=ev.event_uid,
                timestamp=ev.timestamp,
                event_type=ev.event_type,
                page=ev.page or "/",
                product_name=ev.product_name,
                cart_value=ev.cart_value,
                error_code=ev.error_code,
                metadata=_loads_json(ev.metadata_json, {}),
            )
            for ev in sorted(sess.events, key=lambda e: e.timestamp)
        ],
        feedback_items=[_to_feedback_out(fb) for fb in sess.feedback_items],
        friction=_to_friction_out(finding, sess) if finding else None,
        recovery=_to_recovery_out(rec, sess) if rec else None,
    )


@app.get("/api/friction", response_model=List[FrictionOut])
def list_friction_findings(
    category: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    min_score: int = Query(default=0, ge=0, le=100),
    include_none: bool = Query(default=False),
    actor: ActorContext = Depends(require_roles("admin", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """List explainable friction findings with ranked hypotheses, prefix trajectories, and evidence."""
    findings = (
        db.query(FrictionFinding)
        .options(
            joinedload(FrictionFinding.session).joinedload(CustomerSession.feedback_items)
        )
        .order_by(FrictionFinding.risk_score.desc())
        .all()
    )

    out: List[FrictionOut] = []
    for f in findings:
        if not include_none and f.primary_category == "none":
            continue
        if category and f.primary_category != category:
            continue
        if risk_level and f.risk_level != risk_level:
            continue
        if f.risk_score < min_score:
            continue
        out.append(_to_friction_out(f, f.session))
    return out


@app.post("/api/recovery/{recovery_id}", response_model=RecoveryOut)
def update_or_create_recovery(
    recovery_id: int,
    payload: RecoveryUpdateRequest,
    actor: ActorContext = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
):
    """Save edited recovery message draft, status, consent verification, or next action with audit trail."""
    rec = (
        db.query(RecoveryAction)
        .options(
            joinedload(RecoveryAction.session).joinedload(CustomerSession.friction_finding)
        )
        .filter(or_(RecoveryAction.id == recovery_id, RecoveryAction.session_id == recovery_id))
        .first()
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recovery action '{recovery_id}' not found. Run POST /api/analyze first.",
        )

    previous_status = rec.status
    changed_fields: List[str] = []

    effective_consent = (
        payload.customer_consent_verified
        if payload.customer_consent_verified is not None
        else bool(rec.customer_consent_verified)
    )
    if payload.status == "sent" and not effective_consent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Cannot mark recovery action as 'sent' until customer_consent_verified is checked. "
                "Human review and consent verification are mandatory."
            ),
        )

    if payload.message_subject is not None:
        rec.message_subject = payload.message_subject
        rec.edited_by_user = True
        changed_fields.append("message_subject")
    if payload.message_draft is not None:
        rec.message_draft = payload.message_draft
        rec.edited_by_user = True
        changed_fields.append("message_draft")
    if payload.suggested_next_action is not None:
        rec.suggested_next_action = payload.suggested_next_action
        rec.edited_by_user = True
        changed_fields.append("suggested_next_action")
    if payload.delivery_channel is not None and payload.delivery_channel != rec.delivery_channel:
        rec.delivery_channel = payload.delivery_channel
        changed_fields.append("delivery_channel")
    if payload.customer_consent_verified is not None and payload.customer_consent_verified != bool(rec.customer_consent_verified):
        rec.customer_consent_verified = payload.customer_consent_verified
        changed_fields.append("customer_consent_verified")
    if payload.status is not None and payload.status != rec.status:
        rec.status = payload.status
        changed_fields.append("status")

    rec.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(
        AuditEvent(
            action_type="recovery_updated",
            entity_type="recovery_action",
            entity_id=str(rec.id),
            actor_id=actor.actor_id,
            auth_mode=actor.auth_mode,
            previous_status=previous_status,
            new_status=rec.status,
            summary=(
                f"Updated recovery action for session {rec.session.session_key} "
                f"(channel={rec.delivery_channel}, consent={bool(rec.customer_consent_verified)}, "
                f"fields: {', '.join(changed_fields) if changed_fields else 'none'}). "
                "Local workflow state only; no external email/SMS dispatched."
            ),
        )
    )
    db.commit()
    db.refresh(rec)
    logger.info(
        "Updated recovery action id=%d status=%s edited=%s actor=%s",
        rec.id,
        rec.status,
        rec.edited_by_user,
        actor.actor_id,
    )
    return _to_recovery_out(rec, rec.session)


@app.get("/api/reports", response_model=ReportSummaryOut)
def get_reports(
    actor: ActorContext = Depends(require_roles("admin", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """Generate executive summary report and recovery action queue overview from SQLite."""
    dash = get_dashboard(actor=actor, db=db)
    recoveries = (
        db.query(RecoveryAction)
        .options(joinedload(RecoveryAction.session))
        .all()
    )
    feedback_rows = db.query(CustomerFeedback).all()

    priority_counts = {"high": 0, "medium": 0, "low": 0}
    status_counts = {"draft": 0, "approved": 0, "sent": 0, "dismissed": 0}
    for r in recoveries:
        priority_counts[r.priority] = priority_counts.get(r.priority, 0) + 1
        status_counts[r.status] = status_counts.get(r.status, 0) + 1

    theme_counts: Dict[str, int] = {}
    for fb in feedback_rows:
        theme_counts[fb.predicted_theme] = theme_counts.get(fb.predicted_theme, 0) + 1

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    disclosures = [
        RISK_LABEL,
        NLP_MODEL_DISCLOSURE,
        CART_RISK_LABEL,
        (
            f"Dataset provenance: {dash.synthetic_session_count} synthetic demo session(s), "
            f"{dash.real_session_count} uploaded/non-demo session(s)."
        ),
    ]

    lines = [
        "# JourneyPulse AI — Customer Journey Friction & Recovery Report",
        f"Generated: {now.isoformat()}Z",
        "",
        "## Key Metrics",
        f"- Total Sessions: {dash.total_sessions} ({dash.synthetic_session_count} synthetic)",
        f"- Completed Purchases: {dash.completed_sessions}",
        f"- Abandoned Sessions: {dash.abandoned_sessions}",
        f"- High/Critical Risk Sessions (score >= 60): {dash.high_risk_sessions}",
        f"- Estimated Cart Value at Risk (heuristic estimate): ${dash.estimated_cart_value_at_risk:,.2f}",
        f"- Estimated Net Margin Protected (heuristic 35% margin minus incentive cost): ${dash.estimated_net_margin_protected:,.2f}",
        "",
        "## Top Friction Categories",
    ]
    for item in dash.friction_distribution:
        lines.append(
            f"- {item.label}: {item.count} session(s), est. ${item.estimated_cart_value_at_risk:,.2f} at risk"
        )
    lines.extend(
        [
            "",
            "## Top Systemic UX & Business Fixes",
            *[
                f"- [{fx.dimension}] {fx.target}: {fx.primary_issue} -> {fx.recommended_fix}"
                for fx in dash.systemic_fixes
            ],
            "",
            "## Recovery Queue Status",
            f"- Priorities: High={priority_counts['high']}, Medium={priority_counts['medium']}, Low={priority_counts['low']}",
            f"- Statuses: Draft={status_counts['draft']}, Approved={status_counts['approved']}, Sent={status_counts['sent']}, Dismissed={status_counts['dismissed']}",
            "",
            "## Disclosures",
            *[f"- {d}" for d in disclosures],
        ]
    )

    return ReportSummaryOut(
        generated_at=now,
        total_sessions=dash.total_sessions,
        synthetic_sessions=dash.synthetic_session_count,
        abandoned_sessions=dash.abandoned_sessions,
        high_risk_sessions=dash.high_risk_sessions,
        estimated_cart_value_at_risk=dash.estimated_cart_value_at_risk,
        estimated_net_margin_protected=dash.estimated_net_margin_protected,
        cart_value_at_risk_label=CART_RISK_LABEL,
        top_friction_categories=dash.friction_distribution,
        priority_recovery_counts=priority_counts,
        recovery_status_counts=status_counts,
        feedback_theme_counts=theme_counts,
        disclosures=disclosures,
        markdown_report="\n".join(lines),
    )


# --- JourneyPulse AI 2.0 Endpoints ---


@app.post("/api/events", response_model=EventIngestResponse, status_code=status.HTTP_200_OK)
def ingest_events_endpoint(
    payload: Union[EventBatchRequest, EventIngestItem],
    actor: ActorContext = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
):
    """Idempotently ingest a single journey event or a validated batch of events."""
    if isinstance(payload, EventBatchRequest):
        raw_items = [item.model_dump() for item in payload.events]
        batch_name = payload.batch_name
    else:
        raw_items = [payload.model_dump()]
        batch_name = "api_single_event"

    try:
        summary = ingest_api_events(db=db, items=raw_items, batch_name=batch_name)
    except CSVValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    msg = (
        f"Processed {summary['received']} event(s): "
        f"{summary['inserted']} inserted, "
        f"{summary['skipped_duplicates']} duplicate(s) skipped, "
        f"{summary['rejected']} rejected."
    )
    return EventIngestResponse(message=msg, **summary)


@app.get("/api/events/recent", response_model=RecentEventsResponse)
def get_recent_events(
    limit: int = Query(default=50, ge=1, le=200),
    since: Optional[str] = Query(default=None, description="Optional ISO-8601 timezone-aware lower bound"),
    event_type: Optional[str] = Query(default=None),
    actor: ActorContext = Depends(require_roles("admin", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """Return bounded, deterministically sorted recent persisted events for polling UI."""
    query = db.query(JourneyEvent).options(joinedload(JourneyEvent.session))

    if since:
        try:
            since_dt = _parse_tz_aware_utc(since)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        query = query.filter(JourneyEvent.timestamp > since_dt)

    if event_type:
        query = query.filter(JourneyEvent.event_type == event_type.strip().lower())

    rows = (
        query.order_by(JourneyEvent.timestamp.desc(), JourneyEvent.id.desc())
        .limit(limit)
        .all()
    )
    events = [
        RecentEventOut(
            id=ev.id,
            event_uid=ev.event_uid,
            session_id=ev.session_id,
            session_key=ev.session.session_key if ev.session else f"SESSION-{ev.session_id}",
            customer_id=ev.session.customer_id if ev.session else "UNKNOWN",
            timestamp=ev.timestamp,
            event_type=ev.event_type,
            page=ev.page or "/",
            product_name=ev.product_name,
            cart_value=ev.cart_value or 0.0,
            error_code=ev.error_code,
            is_synthetic=bool(ev.session.is_synthetic) if ev.session else False,
        )
        for ev in rows
    ]
    return RecentEventsResponse(
        events=events,
        count=len(events),
        limit=limit,
        polling_note="Backed by SQLite polling (GET /api/events/recent). Not a live browser WebSocket/SSE stream.",
        server_time=datetime.now(timezone.utc).replace(tzinfo=None),
    )


@app.post("/api/simulator/compare", response_model=SimulatorCompareResponse)
def compare_simulator_scenarios(
    payload: SimulatorCompareRequest,
    actor: ActorContext = Depends(require_roles("admin", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """Compare recovery interventions deterministically under transparent editable assumptions."""
    cohort_source = "custom_inputs"
    session_count = payload.session_count
    total_cart_value = payload.total_cart_value

    if payload.session_id is not None:
        sess = db.query(CustomerSession).filter(CustomerSession.id == payload.session_id).first()
        if sess is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Session id {payload.session_id} not found.",
            )
        session_count = 1
        total_cart_value = float(sess.cart_value or 0.0)
        cohort_source = f"session:{sess.session_key}"
    elif payload.friction_category:
        cat = payload.friction_category.strip()
        findings = (
            db.query(FrictionFinding)
            .options(joinedload(FrictionFinding.session))
            .filter(FrictionFinding.primary_category == cat)
            .all()
        )
        matching = [f.session for f in findings if f.session and not f.session.purchased]
        session_count = len(matching)
        total_cart_value = round(sum(float(s.cart_value or 0.0) for s in matching), 2)
        cohort_source = f"cohort:{cat}"
    elif session_count is None or total_cart_value is None:
        abandoned = db.query(CustomerSession).filter(CustomerSession.purchased.is_(False)).all()
        session_count = len(abandoned) if session_count is None else session_count
        total_cart_value = (
            round(sum(float(s.cart_value or 0.0) for s in abandoned), 2)
            if total_cart_value is None
            else total_cart_value
        )
        cohort_source = "cohort:all_unpurchased"

    interventions_input = (
        [item.model_dump(exclude_none=True) for item in payload.interventions]
        if payload.interventions
        else DEFAULT_INTERVENTIONS
    )

    try:
        result = compare_recovery_scenarios(
            session_count=int(session_count or 0),
            total_cart_value=float(total_cart_value or 0.0),
            gross_margin_rate=payload.gross_margin_rate,
            baseline_conversion_rate=payload.baseline_conversion_rate,
            interventions=interventions_input,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return SimulatorCompareResponse(cohort_source=cohort_source, **result)


@app.get("/api/data/sample-csv")
def download_sample_csv():
    """Serve a minimal schema-accurate synthetic sample CSV for format reference."""
    csv_lines = [
        "session_id,customer_id,channel,device,event_uid,timestamp,event_type,page,product_name,cart_value,error_code,feedback_text,is_synthetic,metadata",
        'SAMPLE-001,SYN-CUST-001,web,desktop,SAMPLE-001-E01,2026-12-19T09:00:00Z,page_view,/home,,0,,,true,"{}"',
        'SAMPLE-001,SYN-CUST-001,web,desktop,SAMPLE-001-E02,2026-12-19T09:01:00Z,add_to_cart,/product,Demo Keyboard,139.00,,,true,"{}"',
        'SAMPLE-001,SYN-CUST-001,web,desktop,SAMPLE-001-E03,2026-12-19T09:02:15Z,checkout_start,/checkout,Demo Keyboard,139.00,,,true,"{}"',
        'SAMPLE-001,SYN-CUST-001,web,desktop,SAMPLE-001-E04,2026-12-19T09:03:00Z,payment_failed,/checkout/payment,Demo Keyboard,139.00,CARD_DECLINED_3DS,Card verification failed during checkout,true,"{""method"":""card""}"',
        'SAMPLE-002,SYN-CUST-002,mobile_web,mobile,SAMPLE-002-E01,2026-12-19T09:10:00Z,add_to_cart,/product,Demo Lamp,79.00,,,true,"{}"',
        'SAMPLE-002,SYN-CUST-002,mobile_web,mobile,SAMPLE-002-E02,2026-12-19T09:12:00Z,shipping_info,/checkout/shipping,Demo Lamp,79.00,,,true,"{""shipping_fee"":22.0}"',
        'SAMPLE-002,SYN-CUST-002,mobile_web,mobile,SAMPLE-002-E03,2026-12-19T09:14:30Z,exit_intent,/checkout/shipping,Demo Lamp,79.00,,Shipping charge was unexpectedly high,true,"{}"',
    ]
    return Response(
        content="\n".join(csv_lines) + "\n",
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="journeypulse_sample_schema.csv"'},
    )


@app.get("/api/system/status", response_model=SystemStatusResponse)
def get_system_status(db: Session = Depends(get_db)):
    """Return safe, non-secret runtime configuration, DB counts, and recent ingestion batches."""
    batches = (
        db.query(IngestionBatch)
        .order_by(IngestionBatch.created_at.desc(), IngestionBatch.id.desc())
        .limit(15)
        .all()
    )
    user_count = db.query(UserAccount).filter(UserAccount.is_active.is_(True)).count()
    return SystemStatusResponse(
        product="JourneyPulse AI 2.0",
        version="2.0.0",
        status="ok",
        config=safe_runtime_config(user_count=user_count),
        counts={
            "sessions": db.query(CustomerSession).count(),
            "events": db.query(JourneyEvent).count(),
            "feedback": db.query(CustomerFeedback).count(),
            "friction_findings": db.query(FrictionFinding).count(),
            "recovery_actions": db.query(RecoveryAction).count(),
            "ingestion_batches": db.query(IngestionBatch).count(),
            "audit_events": db.query(AuditEvent).count(),
            "user_accounts": user_count,
        },
        required_csv_columns=sorted(REQUIRED_COLUMNS),
        optional_csv_columns=OPTIONAL_COLUMNS,
        allowed_event_types=ALLOWED_EVENT_TYPES,
        recent_batches=[
            IngestionBatchOut(
                id=b.id,
                batch_name=b.batch_name,
                source_type=b.source_type,
                is_synthetic=b.is_synthetic,
                rows_received=b.rows_received,
                rows_inserted=b.rows_inserted,
                duplicates_skipped=b.duplicates_skipped,
                rows_rejected=b.rows_rejected,
                sessions_touched=b.sessions_touched,
                created_at=b.created_at,
            )
            for b in batches
        ],
        disclosures=[
            RISK_LABEL,
            NLP_MODEL_DISCLOSURE,
            CART_RISK_LABEL,
            "Recovery workflow status 'sent' is stored locally in SQLite; external email/SMS dispatch is disabled.",
            "Live Activity uses HTTP polling over stored SQLite events, not browser WebSocket/SSE streaming.",
        ],
    )


@app.get("/api/audit", response_model=List[AuditEventOut])
def list_audit_events(
    limit: int = Query(default=50, ge=1, le=200),
    actor: ActorContext = Depends(require_roles("admin", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """Return recent human-in-the-loop audit records for recovery actions."""
    rows = (
        db.query(AuditEvent)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .all()
    )
    return [
        AuditEventOut(
            id=r.id,
            action_type=r.action_type,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            actor_id=r.actor_id,
            auth_mode=r.auth_mode,
            previous_status=r.previous_status,
            new_status=r.new_status,
            summary=r.summary,
            created_at=r.created_at,
        )
        for r in rows
    ]


# --- AI Customer Assistant, NLP Evaluation, Auth & Admin Privacy Endpoints ---


@app.post("/api/assistant/respond", response_model=AssistantResponse)
def assistant_respond(
    payload: AssistantRequest,
    actor: ActorContext = Depends(require_roles("admin", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """Return a grounded support response for payment, delivery, or product queries."""
    sess = None
    events: List[JourneyEvent] = []
    if payload.session_id is not None:
        sess = (
            db.query(CustomerSession)
            .options(joinedload(CustomerSession.events))
            .filter(CustomerSession.id == payload.session_id)
            .first()
        )
        if sess is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Session id {payload.session_id} not found.",
            )
        events = list(sess.events)

    try:
        result = generate_assistant_reply(message=payload.message, session=sess, events=events)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return AssistantResponse(**result)


@app.get("/api/nlp/evaluation", response_model=NlpEvaluationResponse)
def get_nlp_evaluation():
    """Evaluate the demo English + Telugu/Tenglish classifier on separate held-out fixtures."""
    return NlpEvaluationResponse(**evaluate_feedback_classifier())


@app.get("/api/auth/me", response_model=AuthMeResponse)
def auth_me(
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
):
    """Return whether auth is active, bootstrap availability, and current actor if signed in."""
    user_count = db.query(UserAccount).filter(UserAccount.is_active.is_(True)).count()
    if authorization and authorization.lower().startswith("bearer "):
        claims = verify_session_token(authorization[7:].strip())
        if claims:
            user = (
                db.query(UserAccount)
                .filter(UserAccount.username == claims["sub"], UserAccount.is_active.is_(True))
                .first()
            )
            if user:
                return AuthMeResponse(
                    authenticated=True,
                    actor_id=user.username,
                    role=user.role,
                    auth_mode="session_token",
                    bootstrap_available=(user_count == 0),
                )
    return AuthMeResponse(
        authenticated=(user_count == 0),
        actor_id="local-reviewer" if user_count == 0 else "anonymous",
        role="local_demo_admin" if user_count == 0 else "none",
        auth_mode="local_demo_no_auth" if user_count == 0 else "login_required",
        bootstrap_available=(user_count == 0),
    )


@app.post("/api/auth/bootstrap", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def bootstrap_first_admin(payload: AuthBootstrapRequest, db: Session = Depends(get_db)):
    """Create the initial admin account only when zero user accounts exist (no hardcoded password)."""
    if db.query(UserAccount).count() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admin account already exists. Sign in via POST /api/auth/login.",
        )
    user = UserAccount(
        username=payload.username.strip(),
        role="admin",
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.add(
        AuditEvent(
            action_type="admin_bootstrapped",
            entity_type="user_account",
            entity_id=user.username,
            actor_id=user.username,
            auth_mode="bootstrap",
            new_status="admin",
            summary=f"Created initial admin account '{user.username}'.",
        )
    )
    db.commit()
    token = issue_session_token(user.username, user.role)
    return AuthTokenResponse(access_token=token, username=user.username, role=user.role)


@app.post("/api/auth/login", response_model=AuthTokenResponse)
def login_user(payload: AuthLoginRequest, db: Session = Depends(get_db)):
    """Verify PBKDF2-SHA256 credentials and issue a signed HMAC session token."""
    user = (
        db.query(UserAccount)
        .filter(UserAccount.username == payload.username.strip())
        .first()
    )
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    token = issue_session_token(user.username, user.role)
    return AuthTokenResponse(access_token=token, username=user.username, role=user.role)


@app.get("/api/admin/users", response_model=List[UserAccountOut])
def list_users(
    actor: ActorContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """List user accounts (admin or local demo mode)."""
    rows = db.query(UserAccount).order_by(UserAccount.id.asc()).all()
    return [
        UserAccountOut(
            id=u.id,
            username=u.username,
            role=u.role,
            is_active=bool(u.is_active),
            created_at=u.created_at,
        )
        for u in rows
    ]


@app.post("/api/admin/users", response_model=UserAccountOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    actor: ActorContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Create an operator account with an explicit RBAC role (admin, analyst, viewer)."""
    existing = (
        db.query(UserAccount)
        .filter(UserAccount.username == payload.username.strip())
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' already exists.",
        )
    user = UserAccount(
        username=payload.username.strip(),
        role=payload.role,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.add(
        AuditEvent(
            action_type="user_created",
            entity_type="user_account",
            entity_id=user.username,
            actor_id=actor.actor_id,
            auth_mode=actor.auth_mode,
            new_status=user.role,
            summary=f"Created user '{user.username}' with role '{user.role}'.",
        )
    )
    db.commit()
    db.refresh(user)
    return UserAccountOut(
        id=user.id,
        username=user.username,
        role=user.role,
        is_active=bool(user.is_active),
        created_at=user.created_at,
    )


@app.post("/api/admin/privacy/mask-pii", response_model=PrivacyMaskResponse)
def mask_stored_pii(
    actor: ActorContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Anonymize customer names and mask customer emails in persisted sessions."""
    sessions = db.query(CustomerSession).all()
    masked_count = 0
    for s in sessions:
        changed = False
        if s.customer_name and s.customer_name != "Anonymized Customer":
            s.customer_name = "Anonymized Customer"
            changed = True
        masked_mail = mask_email(s.customer_email)
        if s.customer_email and masked_mail and s.customer_email != masked_mail:
            s.customer_email = masked_mail
            changed = True
        if changed:
            masked_count += 1

    db.add(
        AuditEvent(
            action_type="privacy_mask_pii",
            entity_type="customer_sessions",
            entity_id="all",
            actor_id=actor.actor_id,
            auth_mode=actor.auth_mode,
            summary=f"Masked/anonymized PII fields across {masked_count} session(s).",
        )
    )
    db.commit()
    return PrivacyMaskResponse(
        message=f"Privacy masking applied to {masked_count} session(s) and logged to audit trail.",
        sessions_masked=masked_count,
    )


@app.get("/api/admin/suppression", response_model=List[SuppressionEntryOut])
def list_suppression_entries(
    actor: ActorContext = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
):
    """List customer opt-out / suppression entries."""
    rows = db.query(SuppressionEntry).order_by(SuppressionEntry.created_at.desc()).all()
    return [
        SuppressionEntryOut(
            id=r.id,
            identifier=r.identifier,
            channel=r.channel,
            reason=r.reason,
            created_at=r.created_at,
        )
        for r in rows
    ]


@app.post("/api/admin/suppression", response_model=SuppressionEntryOut, status_code=status.HTTP_201_CREATED)
def add_suppression_entry(
    payload: SuppressionCreateRequest,
    actor: ActorContext = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
):
    """Add an email, phone, or customer_id to the opt-out suppression list."""
    ident = payload.identifier.strip().lower()
    existing = db.query(SuppressionEntry).filter(SuppressionEntry.identifier == ident).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Identifier '{ident}' is already suppressed.",
        )
    entry = SuppressionEntry(
        identifier=ident,
        channel=payload.channel,
        reason=payload.reason.strip(),
    )
    db.add(entry)
    db.add(
        AuditEvent(
            action_type="suppression_added",
            entity_type="suppression_list",
            entity_id=ident,
            actor_id=actor.actor_id,
            auth_mode=actor.auth_mode,
            new_status=payload.channel,
            summary=f"Suppressed '{ident}' for channel '{payload.channel}' ({payload.reason}).",
        )
    )
    db.commit()
    db.refresh(entry)
    return SuppressionEntryOut(
        id=entry.id,
        identifier=entry.identifier,
        channel=entry.channel,
        reason=entry.reason,
        created_at=entry.created_at,
    )


@app.post("/api/recovery/{recovery_id}/dispatch", response_model=DispatchResponse)
def dispatch_recovery_action(
    recovery_id: int,
    payload: Optional[DispatchRequest] = None,
    actor: ActorContext = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
):
    """Dispatch an approved, consented recovery message via configured SMTP/Twilio provider."""
    rec = (
        db.query(RecoveryAction)
        .options(joinedload(RecoveryAction.session))
        .filter(or_(RecoveryAction.id == recovery_id, RecoveryAction.session_id == recovery_id))
        .first()
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recovery action '{recovery_id}' not found.",
        )

    sess = rec.session
    recipient = (
        payload.recipient_override.strip()
        if payload and payload.recipient_override
        else sess.customer_email
    )
    channel = rec.delivery_channel or "email"

    candidates = [c.lower() for c in [recipient or "", sess.customer_email or "", sess.customer_id or ""] if c]
    suppressed = (
        db.query(SuppressionEntry)
        .filter(
            SuppressionEntry.identifier.in_(candidates),
            SuppressionEntry.channel.in_(["all", channel]),
        )
        .first()
        is not None
    )

    try:
        result = dispatch_recovery_message(
            channel=channel,
            status=rec.status,
            consent_verified=bool(rec.customer_consent_verified),
            is_suppressed=suppressed,
            recipient=recipient,
            subject=rec.message_subject,
            body=rec.message_draft,
        )
    except (DispatchConfigError, DispatchPolicyError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        logger.error("External provider dispatch failed for recovery_id=%d: %s", rec.id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"External provider error: {exc}",
        )

    previous_status = rec.status
    rec.status = "sent"
    rec.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(
        AuditEvent(
            action_type="recovery_dispatched",
            entity_type="recovery_action",
            entity_id=str(rec.id),
            actor_id=actor.actor_id,
            auth_mode=actor.auth_mode,
            previous_status=previous_status,
            new_status="sent",
            summary=(
                f"Dispatched via {result['provider']} ({result['channel']}); "
                f"receipt={result['provider_message_id']}"
            ),
        )
    )
    db.commit()
    return DispatchResponse(
        message=f"Dispatched via {result['provider']} ({result['channel']}).",
        recovery_id=rec.id,
        channel=result["channel"],
        provider=result["provider"],
        provider_message_id=result["provider_message_id"],
        status=rec.status,
    )


@app.post("/api/ml/evaluate-payment-model", response_model=PaymentEvalResponse)
async def evaluate_payment_model_endpoint(
    file: UploadFile = File(...),
    actor: ActorContext = Depends(require_roles("admin", "analyst")),
):
    """Evaluate a binary payment-failure Logistic Regression model on a real historical CSV."""
    file_bytes = await file.read()
    try:
        validate_csv_upload_meta(file.filename, len(file_bytes))
        result = evaluate_payment_risk_on_historical_csv(file_bytes)
    except (ValueError, HistoricalEvalError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return PaymentEvalResponse(**result)
