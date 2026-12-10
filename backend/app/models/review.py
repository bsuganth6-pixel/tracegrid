"""ReviewDecision, ReviewStatus models."""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.investigation import Investigation


class ReviewStatus(str, PyEnum):
    """Review status enum."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_MORE_INFO = "needs_more_info"
    ESCALATED = "escalated"
    CANCELLED = "cancelled"


class ReviewDecisionType(str, PyEnum):
    """Review decision type enum."""

    INVESTIGATION_CLOSURE = "investigation_closure"
    INDICATOR_VALIDATION = "indicator_validation"
    CORRELATION_VALIDATION = "correlation_validation"
    EVIDENCE_ACCEPTANCE = "evidence_acceptance"
    RISK_SCORE_APPROVAL = "risk_score_approval"
    NOTICE_ISSUANCE = "notice_issuance"
    ESCALATION = "escalation"
    CUSTOM = "custom"


class ReviewDecision(BaseModel):
    """Review decision model for approval workflows."""

    __tablename__ = "review_decisions"

    type: Mapped[ReviewDecisionType] = mapped_column(nullable=False, index=True)
    status: Mapped[ReviewStatus] = mapped_column(
        default=ReviewStatus.PENDING,
        nullable=False,
        index=True,
    )

    # Subject
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    subject_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    subject_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)

    # Decision
    decision: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # approved, rejected, etc.
    rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    conditions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array

    # Reviewer
    reviewer_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assigned_to_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Timing
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    due_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Escalation
    escalated_from_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("review_decisions.id"),
        nullable=True,
    )
    escalation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Metadata
    metadata_: Mapped[Optional[str]] = mapped_column("metadata", Text, nullable=True)  # JSON

    # Relationships
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="review_decisions",
    )
    reviewer: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="review_decisions",
        foreign_keys=[reviewer_id],
    )
    assigned_to: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[assigned_to_id],
    )
    escalated_from: Mapped[Optional["ReviewDecision"]] = relationship(
        "ReviewDecision",
        remote_side="ReviewDecision.id",
    )

    __table_args__ = (
        Index("ix_review_decision_status_type", "status", "type"),
        Index("ix_review_decision_investigation_status", "investigation_id", "status"),
        Index("ix_review_decision_assignee_status", "assigned_to_id", "status"),
        Index("ix_review_decision_due_date", "due_date"),
    )

    def __repr__(self) -> str:
        return f"<ReviewDecision(type={self.type}, status={self.status})>"
