"""SQLAlchemy ORM models for JourneyPulse AI."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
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

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    event_uid = Column(String(80), nullable=False)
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
    status = Column(String(32), default="draft", index=True)
    edited_by_user = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=utcnow)

    session = relationship("CustomerSession", back_populates="recovery_action")
