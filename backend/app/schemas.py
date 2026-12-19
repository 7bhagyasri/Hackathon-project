"""Pydantic schemas for JourneyPulse AI REST API."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    message: str
    batch_name: str
    is_synthetic: bool
    rows_ingested: int
    sessions_created_or_updated: int
    feedback_records_created: int
    replaced_existing: bool


class AnalyzeRequest(BaseModel):
    reanalyze_all: bool = True


class AnalyzeResponse(BaseModel):
    message: str
    sessions_analyzed: int
    friction_detected_count: int
    high_risk_count: int
    recovery_actions_generated: int
    nlp_model_disclosure: str


class FunnelStage(BaseModel):
    stage: str
    count: int
    conversion_from_previous_pct: float


class FrictionCategoryCount(BaseModel):
    category: str
    label: str
    count: int
    estimated_cart_value_at_risk: float


class SystemicFixOut(BaseModel):
    dimension: str
    target: str
    affected_sessions: int
    estimated_cart_value_at_risk: float
    primary_issue: str
    recommended_fix: str


class DashboardResponse(BaseModel):
    total_sessions: int
    completed_sessions: int
    abandoned_sessions: int
    browsing_only_sessions: int
    high_risk_sessions: int
    average_risk_score: float
    estimated_cart_value_at_risk: float
    estimated_net_margin_protected: float
    cart_value_at_risk_label: str
    synthetic_session_count: int
    real_session_count: int
    friction_distribution: List[FrictionCategoryCount]
    funnel: List[FunnelStage]
    systemic_fixes: List[SystemicFixOut] = Field(default_factory=list)
    nlp_model_disclosure: str
    risk_score_disclosure: str


class EventOut(BaseModel):
    id: int
    event_uid: str
    timestamp: datetime
    event_type: str
    page: str
    product_name: Optional[str] = None
    cart_value: float
    error_code: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class FeedbackOut(BaseModel):
    id: int
    feedback_text: str
    predicted_theme: str
    confidence: float
    is_ambiguous: bool
    language: Optional[str] = None
    model_disclosure: str


class ScoreFactor(BaseModel):
    factor: str
    points: int
    detail: str
    evidence_uids: List[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    event_uid: str
    timestamp: str
    event_type: str
    page: str
    error_code: Optional[str] = None
    detail: str


class CausalHypothesis(BaseModel):
    rank: int
    category: str
    cause: str
    confidence_share_pct: float
    signal_points: int
    evidence_summary: str
    is_hypothesis: bool = True


class PrefixPrediction(BaseModel):
    step_index: int
    event_uid: str
    event_type: str
    page: str
    timestamp: str
    risk_score: int
    risk_level: str
    predicted_primary_cause: str
    in_session_trigger: Optional[str] = None


class FrictionOut(BaseModel):
    id: int
    session_id: int
    session_key: str
    customer_id: str
    customer_name: Optional[str] = None
    cart_value: float
    purchase_status: str
    is_synthetic: bool
    primary_category: str
    detected_categories: List[str]
    risk_score: int
    risk_level: str
    risk_label: str
    score_breakdown: List[ScoreFactor]
    causal_hypotheses: List[CausalHypothesis] = Field(default_factory=list)
    prefix_trajectory: List[PrefixPrediction] = Field(default_factory=list)
    likely_root_cause: str
    explanation: str
    evidence: List[EvidenceItem]
    feedback_items: List[FeedbackOut] = Field(default_factory=list)
    analyzed_at: datetime


class RecoveryOut(BaseModel):
    id: int
    session_id: int
    session_key: str
    customer_id: str
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    cart_value: float
    risk_score: int
    risk_level: str
    friction_category: str
    priority: str
    intervention_type: str
    suggested_next_action: str
    message_subject: str
    message_draft: str
    estimated_incentive_cost: float = 0.0
    estimated_net_margin_protected: float = 0.0
    recommended_alternatives: List[str] = Field(default_factory=list)
    delivery_channel: str = "email"
    customer_consent_verified: bool = False
    status: str
    edited_by_user: bool
    updated_at: datetime


class SessionSummaryOut(BaseModel):
    id: int
    session_key: str
    customer_id: str
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    channel: str
    device: str
    started_at: datetime
    ended_at: datetime
    duration_seconds: float
    event_count: int
    max_time_gap_seconds: float
    checkout_attempts: int
    payment_failures: int
    cart_value: float
    purchased: bool
    purchase_status: str
    is_synthetic: bool
    source_batch: str
    primary_friction: Optional[str] = None
    risk_score: Optional[int] = None
    risk_level: Optional[str] = None


class SessionDetailOut(SessionSummaryOut):
    event_sequence: List[str]
    events: List[EventOut]
    feedback_items: List[FeedbackOut]
    friction: Optional[FrictionOut] = None
    recovery: Optional[RecoveryOut] = None


class RecoveryUpdateRequest(BaseModel):
    message_subject: Optional[str] = Field(default=None, min_length=1, max_length=200)
    message_draft: Optional[str] = Field(default=None, min_length=1, max_length=5000)
    status: Optional[str] = Field(default=None, pattern="^(draft|approved|sent|dismissed)$")
    suggested_next_action: Optional[str] = Field(default=None, min_length=1, max_length=1000)
    delivery_channel: Optional[str] = Field(default=None, pattern="^(email|sms|whatsapp_draft|in_app)$")
    customer_consent_verified: Optional[bool] = None


class ReportSummaryOut(BaseModel):
    generated_at: datetime
    total_sessions: int
    synthetic_sessions: int
    abandoned_sessions: int
    high_risk_sessions: int
    estimated_cart_value_at_risk: float
    estimated_net_margin_protected: float
    cart_value_at_risk_label: str
    top_friction_categories: List[FrictionCategoryCount]
    priority_recovery_counts: Dict[str, int]
    recovery_status_counts: Dict[str, int]
    feedback_theme_counts: Dict[str, int]
    disclosures: List[str]
    markdown_report: str


# --- JourneyPulse AI 2.0: Event Ingestion, Activity Feed, Simulator & Ops Schemas ---


class EventIngestItem(BaseModel):
    event_uid: str = Field(..., min_length=1, max_length=80)
    session_key: str = Field(..., min_length=1, max_length=64)
    customer_id: str = Field(..., min_length=1, max_length=64)
    timestamp: str = Field(..., min_length=10, max_length=64)
    event_type: str = Field(..., min_length=1, max_length=64)
    page: str = Field(default="/", max_length=120)
    product_name: Optional[str] = Field(default=None, max_length=160)
    product_category: Optional[str] = Field(default=None, max_length=80)
    cart_value: float = Field(default=0.0, ge=0.0)
    error_code: Optional[str] = Field(default=None, max_length=64)
    channel: str = Field(default="web", max_length=40)
    device: str = Field(default="desktop", max_length=40)
    is_synthetic: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EventBatchRequest(BaseModel):
    batch_name: str = Field(default="api_events", min_length=1, max_length=120)
    events: List[EventIngestItem] = Field(..., min_length=1)


class EventRejection(BaseModel):
    index: int
    event_uid: Optional[str] = None
    reason: str


class EventIngestResponse(BaseModel):
    message: str
    batch_name: str
    received: int
    inserted: int
    skipped_duplicates: int
    rejected: int
    sessions_touched: int
    rejections: List[EventRejection] = Field(default_factory=list)


class RecentEventOut(BaseModel):
    id: int
    event_uid: str
    session_id: int
    session_key: str
    customer_id: str
    timestamp: datetime
    event_type: str
    page: str
    product_name: Optional[str] = None
    cart_value: float
    error_code: Optional[str] = None
    is_synthetic: bool = False


class RecentEventsResponse(BaseModel):
    events: List[RecentEventOut]
    count: int
    limit: int
    polling_note: str
    server_time: datetime


class SimulatorInterventionInput(BaseModel):
    key: str = Field(..., min_length=1, max_length=64)
    label: Optional[str] = Field(default=None, max_length=120)
    cost_per_session: Optional[float] = Field(default=None, ge=0.0)
    discount_rate: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    response_low: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    response_mid: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    response_high: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class SimulatorCompareRequest(BaseModel):
    session_count: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    total_cart_value: Optional[float] = Field(default=None, ge=0.0)
    session_id: Optional[int] = None
    friction_category: Optional[str] = None
    gross_margin_rate: float = Field(default=0.35, ge=0.0, le=1.0)
    baseline_conversion_rate: float = Field(default=0.05, ge=0.0, le=1.0)
    interventions: List[SimulatorInterventionInput] = Field(default_factory=list)


class SimulatorCaseOut(BaseModel):
    effective_total_conversion_rate: float
    incremental_conversion_rate: float
    expected_incremental_orders: float
    expected_gross_value: float
    expected_gross_margin: float
    incentive_and_ops_cost: float
    estimated_net_value: float


class SimulatorScenarioOut(BaseModel):
    key: str
    label: str
    description: str
    best_for: List[str]
    assumptions: Dict[str, float]
    low: SimulatorCaseOut
    mid: SimulatorCaseOut
    high: SimulatorCaseOut
    validation_recommendation: str


class SimulatorCompareResponse(BaseModel):
    disclosure: str
    cohort_source: str
    cohort: Dict[str, Any]
    formulas: List[str]
    scenarios: List[SimulatorScenarioOut]


class IngestionBatchOut(BaseModel):
    id: int
    batch_name: str
    source_type: str
    is_synthetic: bool
    rows_received: int
    rows_inserted: int
    duplicates_skipped: int
    rows_rejected: int
    sessions_touched: int
    created_at: datetime


class AuditEventOut(BaseModel):
    id: int
    action_type: str
    entity_type: str
    entity_id: str
    actor_id: str
    auth_mode: str
    previous_status: Optional[str] = None
    new_status: Optional[str] = None
    summary: str
    created_at: datetime


class SystemStatusResponse(BaseModel):
    product: str
    version: str
    status: str
    config: Dict[str, Any]
    counts: Dict[str, int]
    required_csv_columns: List[str]
    optional_csv_columns: List[str]
    allowed_event_types: List[str]
    recent_batches: List[IngestionBatchOut]
    disclosures: List[str]


# --- AI Customer Assistant, NLP Evaluation & RBAC Admin Schemas ---


class AssistantRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)
    session_id: Optional[int] = None


class AssistantResponse(BaseModel):
    intent: str
    language_detected: str
    reply: str
    grounded_facts: List[str] = Field(default_factory=list)
    suggested_actions: List[str] = Field(default_factory=list)
    disclosure: str


class NlpEvalSplit(BaseModel):
    sample_count: int
    correct_count: int
    ambiguous_count: int
    fixture_accuracy: float
    samples: List[Dict[str, Any]] = Field(default_factory=list)


class NlpEvaluationResponse(BaseModel):
    disclosure: str
    runtime_mode: str
    training_sample_count: int
    english_eval: NlpEvalSplit
    telugu_eval: NlpEvalSplit


class AuthBootstrapRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern="^[a-zA-Z0-9_.-]+$")
    password: str = Field(..., min_length=8, max_length=128)


class AuthLoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class AuthMeResponse(BaseModel):
    authenticated: bool
    actor_id: str
    role: str
    auth_mode: str
    bootstrap_available: bool


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern="^[a-zA-Z0-9_.-]+$")
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(default="analyst", pattern="^(admin|analyst|viewer)$")


class UserAccountOut(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime


class PrivacyMaskResponse(BaseModel):
    message: str
    sessions_masked: int


class DispatchRequest(BaseModel):
    recipient_override: Optional[str] = Field(default=None, max_length=160)


class DispatchResponse(BaseModel):
    message: str
    recovery_id: int
    channel: str
    provider: str
    provider_message_id: str
    status: str


class SuppressionCreateRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=160)
    channel: str = Field(default="all", pattern="^(all|email|sms)$")
    reason: str = Field(default="customer_opt_out", min_length=2, max_length=240)


class SuppressionEntryOut(BaseModel):
    id: int
    identifier: str
    channel: str
    reason: str
    created_at: datetime


class PaymentEvalResponse(BaseModel):
    sessions_total: int
    train_sessions: int
    holdout_sessions: int
    positive_rate_test: float
    holdout_accuracy: float
    holdout_precision: float
    holdout_recall: float
    holdout_f1: float
    confusion_matrix: Dict[str, int]
    disclosure: str
