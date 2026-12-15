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
    model_disclosure: str


class ScoreFactor(BaseModel):
    factor: str
    points: int
    detail: str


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
