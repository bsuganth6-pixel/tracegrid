"""Investigation and InvestigationMember models."""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.complaint import Complaint
    from app.models.indicator import Indicator
    from app.models.correlation import Correlation, MatchRule
    from app.models.enrichment import EnrichmentJob
    from app.models.evidence import Evidence
    from app.models.risk import RiskScore
    from app.models.review import ReviewDecision
    from app.models.notice import NoticeDraft
    from app.models.monitoring import MonitoredIndicator


class InvestigationStatus(str, PyEnum):
    """Investigation status enum."""

    DRAFT = "draft"
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    CLOSED = "closed"
    ARCHIVED = "archived"


class InvestigationPriority(str, PyEnum):
    """Investigation priority enum."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Investigation(BaseModel):
    """Investigation model."""

    __tablename__ = "investigations"

    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[InvestigationStatus] = mapped_column(
        default=InvestigationStatus.DRAFT,
        nullable=False,
        index=True,
    )
    priority: Mapped[InvestigationPriority] = mapped_column(
        default=InvestigationPriority.MEDIUM,
        nullable=False,
        index=True,
    )

    # Ownership
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Dates
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    closed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    due_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Metadata
    tags: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    metadata_: Mapped[Optional[str]] = mapped_column("metadata", Text, nullable=True)  # JSON

    # Relationships
    owner: Mapped["User"] = relationship("User", back_populates="investigations", foreign_keys=[owner_id])
    members: Mapped[List["InvestigationMember"]] = relationship(
        "InvestigationMember",
        back_populates="investigation",
        cascade="all, delete-orphan",
    )
    complaints: Mapped[List["Complaint"]] = relationship(
        "Complaint",
        back_populates="investigation",
    )
    indicators: Mapped[List["Indicator"]] = relationship(
        "Indicator",
        back_populates="investigation",
    )
    correlations: Mapped[List["Correlation"]] = relationship(
        "Correlation",
        back_populates="investigation",
    )
    enrichment_jobs: Mapped[List["EnrichmentJob"]] = relationship(
        "EnrichmentJob",
        back_populates="investigation",
    )
    evidence: Mapped[List["Evidence"]] = relationship(
        "Evidence",
        back_populates="investigation",
    )
    risk_scores: Mapped[List["RiskScore"]] = relationship(
        "RiskScore",
        back_populates="investigation",
    )
    review_decisions: Mapped[List["ReviewDecision"]] = relationship(
        "ReviewDecision",
        back_populates="investigation",
    )
    notice_drafts: Mapped[List["NoticeDraft"]] = relationship(
        "NoticeDraft",
        back_populates="investigation",
    )
    monitored_indicators: Mapped[List["MonitoredIndicator"]] = relationship(
        "MonitoredIndicator",
        back_populates="investigation",
    )
    match_rules: Mapped[List["MatchRule"]] = relationship(
        "MatchRule",
        back_populates="investigation",
    )

    __table_args__ = (
        Index("ix_investigation_owner_status", "owner_id", "status"),
        Index("ix_investigation_status_priority", "status", "priority"),
        Index("ix_investigation_due_date", "due_date"),
    )

    def __repr__(self) -> str:
        return f"<Investigation(title={self.title}, status={self.status})>"


class InvestigationMemberRole(str, PyEnum):
    """Investigation member role enum."""

    OWNER = "owner"
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


class InvestigationMember(BaseModel):
    """Investigation member model for collaboration."""

    __tablename__ = "investigation_members"

    investigation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[InvestigationMemberRole] = mapped_column(
        default=InvestigationMemberRole.VIEWER,
        nullable=False,
    )
    invited_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )
    joined_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    investigation: Mapped["Investigation"] = relationship("Investigation", back_populates="members")
    user: Mapped["User"] = relationship("User", back_populates="investigation_memberships", foreign_keys=[user_id])
    invited_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[invited_by_id])

    __table_args__ = (
        UniqueConstraint("investigation_id", "user_id", name="uq_investigation_member"),
        Index("ix_investigation_member_investigation_id", "investigation_id"),
        Index("ix_investigation_member_user_id", "user_id"),
    )

    def __repr__(self) -> str:
        return f"<InvestigationMember(investigation_id={self.investigation_id}, user_id={self.user_id}, role={self.role})>"
