"""SQLAlchemy ORM models for JourneyPulse AI."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    """Return timezone-naive UTC datetime for SQLite consistency."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CustomerSession(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    session_key = Column(String(64), unique=True, nullable=False, index=True)
    customer_id = Column(String(64), nullable=False, index=True)
    customer_name = Column(String(120), nullable=True)
    customer_email = Column(String(160), nullable=True)
    channel = Column(String(40), default="web")
    device = Column(String(40), default="desktop")
    started_at = Column(DateTime, nullable=False)
    ended_at = Column(DateTime, nullable=False)
    duration_seconds = Column(Float, default=0.0)
    event_count = Column(Integer, default=0)
    max_time_gap_seconds = Column(Float, default=0.0)
    checkout_attempts = Column(Integer, default=0)
    payment_failures = Column(Integer, default=0)
    cart_value = Column(Float, default=0.0)
    purchased = Column(Boolean, default=False)
    purchase_status = Column(String(32), default="browsing_only", index=True)
    event_sequence = Column(Text, default="[]")
    is_synthetic = Column(Boolean, default=False)
    source_batch = Column(String(120), default="upload")
    created_at = Column(DateTime, default=utcnow)

    events = relationship(
        "JourneyEvent",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="JourneyEvent.timestamp",
    )
    feedback_items = relationship(
        "CustomerFeedback",
        back_populates="session",
        cascade="all, delete-orphan",
    )
    friction_finding = relationship(
        "FrictionFinding",
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )
    recovery_action = relationship(
        "RecoveryAction",
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )


class JourneyEvent(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("event_uid", name="uq_events_event_uid"),
    )

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    event_uid = Column(String(80), nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    page = Column(String(120), default="/")
    product_name = Column(String(160), nullable=True)
    cart_value = Column(Float, default=0.0)
    error_code = Column(String(64), nullable=True)
    metadata_json = Column(Text, default="{}")

    session = relationship("CustomerSession", back_populates="events")


class CustomerFeedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    feedback_text = Column(Text, nullable=False)
    predicted_theme = Column(String(64), default="ambiguous_or_unknown")
    confidence = Column(Float, default=0.0)
    is_ambiguous = Column(Boolean, default=True)
    model_disclosure = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=utcnow)

    session = relationship("CustomerSession", back_populates="feedback_items")


class FrictionFinding(Base):
    __tablename__ = "friction_findings"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    primary_category = Column(String(64), nullable=False, index=True)
    detected_categories_json = Column(Text, default="[]")
    risk_score = Column(Integer, nullable=False, index=True)
    risk_level = Column(String(24), nullable=False, index=True)
    risk_label = Column(String(200), nullable=False)
    score_breakdown_json = Column(Text, default="[]")
    likely_root_cause = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    evidence_json = Column(Text, default="[]")
    causal_hypotheses_json = Column(Text, default="[]")
    prefix_predictions_json = Column(Text, default="[]")
    analyzed_at = Column(DateTime, default=utcnow)

    session = relationship("CustomerSession", back_populates="friction_finding")


class RecoveryAction(Base):
    __tablename__ = "recovery_actions"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    friction_category = Column(String(64), nullable=False)
    priority = Column(String(24), nullable=False, index=True)
    intervention_type = Column(String(120), nullable=False)
    suggested_next_action = Column(Text, nullable=False)
    message_subject = Column(String(200), nullable=False)
    message_draft = Column(Text, nullable=False)
    estimated_incentive_cost = Column(Float, default=0.0)
    estimated_net_margin_protected = Column(Float, default=0.0)
    recommended_alternatives_json = Column(Text, default="[]")
    delivery_channel = Column(String(32), default="email")
    customer_consent_verified = Column(Boolean, default=False)
    status = Column(String(32), default="draft", index=True)
    edited_by_user = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=utcnow)

    session = relationship("CustomerSession", back_populates="recovery_action")


class IngestionBatch(Base):
    __tablename__ = "ingestion_batches"

    id = Column(Integer, primary_key=True, index=True)
    batch_name = Column(String(160), nullable=False, index=True)
    source_type = Column(String(32), nullable=False)  # csv_upload | synthetic_demo | api_events
    is_synthetic = Column(Boolean, default=False)
    rows_received = Column(Integer, default=0)
    rows_inserted = Column(Integer, default=0)
    duplicates_skipped = Column(Integer, default=0)
    rows_rejected = Column(Integer, default=0)
    sessions_touched = Column(Integer, default=0)
    created_at = Column(DateTime, default=utcnow, index=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, index=True)
    action_type = Column(String(64), nullable=False, index=True)
    entity_type = Column(String(64), nullable=False)
    entity_id = Column(String(80), nullable=False, index=True)
    actor_id = Column(String(64), nullable=False, default="local-reviewer")
    auth_mode = Column(String(40), nullable=False, default="local_demo_no_auth")
    previous_status = Column(String(32), nullable=True)
    new_status = Column(String(32), nullable=True)
    summary = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow, index=True)


class UserAccount(Base):
    __tablename__ = "user_accounts"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    role = Column(String(24), nullable=False, default="analyst")  # admin | analyst | viewer
    password_hash = Column(String(256), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)


class SuppressionEntry(Base):
    __tablename__ = "suppression_list"

    id = Column(Integer, primary_key=True, index=True)
    identifier = Column(String(160), unique=True, nullable=False, index=True)  # email, phone, or customer_id
    channel = Column(String(32), default="all")  # all | email | sms
    reason = Column(String(240), default="customer_opt_out")
    created_at = Column(DateTime, default=utcnow)
