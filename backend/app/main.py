"""FastAPI application and REST endpoints for JourneyPulse AI."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import logging
from typing import Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from .database import get_db, init_db
from .demo_data import ensure_sample_csv
from .friction_engine import RISK_LABEL, analyze_session_friction, extract_shipping_fee
from .ingestion import CSVValidationError, ingest_dataframe, validate_and_parse_csv
from .models import (
    CustomerFeedback,
    CustomerSession,
    FrictionFinding,
    RecoveryAction,
)
from .nlp_engine import NLP_MODEL_DISCLOSURE, classify_feedback
from .recovery_engine import generate_recovery_recommendation
from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    DashboardResponse,
    EventOut,
    FeedbackOut,
    FrictionCategoryCount,
    FrictionOut,
    FunnelStage,
    RecoveryOut,
    RecoveryUpdateRequest,
    ReportSummaryOut,
    SessionDetailOut,
    SessionSummaryOut,
    SystemicFixOut,
    UploadResponse,
)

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
    title="JourneyPulse AI API",
    description="Explainable Customer Journey Friction Detection and Recovery Assistant",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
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
        model_disclosure=fb.model_disclosure,
    )


def _to_friction_out(finding: FrictionFinding, sess: CustomerSession) -> FrictionOut:
    return FrictionOut(
        id=finding.id,
        session_id=sess.id,
        session_key=sess.session_key,
        customer_id=sess.customer_id,
        customer_name=sess.customer_name,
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


def _to_recovery_out(rec: RecoveryAction, sess: CustomerSession) -> RecoveryOut:
    risk_score = sess.friction_finding.risk_score if sess.friction_finding else 0
    risk_level = sess.friction_finding.risk_level if sess.friction_finding else "low"
    return RecoveryOut(
        id=rec.id,
        session_id=sess.id,
        session_key=sess.session_key,
        customer_id=sess.customer_id,
        customer_name=sess.customer_name,
        customer_email=sess.customer_email,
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
    db: Session = Depends(get_db),
):
    """Ingest customer journey CSV data or load the clearly labelled synthetic demo CSV."""
    if demo:
        csv_path = ensure_sample_csv(150)
        file_bytes = csv_path.read_bytes()
        batch_name = "synthetic_demo_150"
        force_synthetic = True
    else:
        if file is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide a CSV file in multipart field 'file' or pass ?demo=true.",
            )
        if file.filename and not file.filename.lower().endswith(".csv"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file type. Only .csv files are supported.",
            )
        file_bytes = await file.read()
        batch_name = file.filename or "uploaded_csv"
        force_synthetic = None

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
    )
    return UploadResponse(
        message="Journey events validated, sessionized, and persisted to SQLite.",
        **summary,
    )


@app.post("/api/analyze", response_model=AnalyzeResponse)
def run_analysis(
    payload: Optional[AnalyzeRequest] = None,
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
def get_dashboard(db: Session = Depends(get_db)):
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
    limit: int = Query(default=200, ge=1, le=1000),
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
                customer_name=s.customer_name,
                customer_email=s.customer_email,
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
def get_session_detail(session_ref: str, db: Session = Depends(get_db)):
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
        customer_name=sess.customer_name,
        customer_email=sess.customer_email,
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
    db: Session = Depends(get_db),
):
    """Save edited recovery message draft, status, or next business action."""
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

    if payload.message_subject is not None:
        rec.message_subject = payload.message_subject
        rec.edited_by_user = True
    if payload.message_draft is not None:
        rec.message_draft = payload.message_draft
        rec.edited_by_user = True
    if payload.suggested_next_action is not None:
        rec.suggested_next_action = payload.suggested_next_action
        rec.edited_by_user = True
    if payload.status is not None:
        rec.status = payload.status

    rec.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(rec)
    logger.info("Updated recovery action id=%d status=%s edited=%s", rec.id, rec.status, rec.edited_by_user)
    return _to_recovery_out(rec, rec.session)


@app.get("/api/reports", response_model=ReportSummaryOut)
def get_reports(db: Session = Depends(get_db)):
    """Generate executive summary report and recovery action queue overview from SQLite."""
    dash = get_dashboard(db)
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
