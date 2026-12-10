"""Correlation, CorrelationType, MatchRule models."""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, func, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.investigation import Investigation
    from app.models.indicator import Indicator


class CorrelationType(str, PyEnum):
    """Correlation type enum."""

    EXACT_MATCH = "exact_match"
    FUZZY_MATCH = "fuzzy_match"
    PATTERN_MATCH = "pattern_match"
    TEMPORAL = "temporal"
    GEOGRAPHIC = "geographic"
    BEHAVIORAL = "behavioral"
    INFRASTRUCTURE = "infrastructure"
    ATTRIBUTION = "attribution"
    CUSTOM = "custom"


class CorrelationStatus(str, PyEnum):
    """Correlation status enum."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REVIEWED = "reviewed"
    DISMISSED = "dismissed"


class Correlation(BaseModel):
    """Correlation model linking indicators."""

    __tablename__ = "correlations"

    type: Mapped[CorrelationType] = mapped_column(
        nullable=False,
        index=True,
    )
    status: Mapped[CorrelationStatus] = mapped_column(
        default=CorrelationStatus.PENDING,
        nullable=False,
        index=True,
    )
    confidence: Mapped[float] = mapped_column(default=0.0, nullable=False)
    score: Mapped[float] = mapped_column(default=0.0, nullable=False)

    # Primary indicator
    indicator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("indicators.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Related indicator
    related_indicator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("indicators.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Context
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    match_rule_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("match_rules.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Details
    match_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    evidence: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Timing
    matched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    reviewed_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )

    # Relationships
    indicator: Mapped["Indicator"] = relationship(
        "Indicator",
        back_populates="correlations",
        foreign_keys=[indicator_id],
    )
    related_indicator: Mapped["Indicator"] = relationship(
        "Indicator",
        back_populates="related_correlations",
        foreign_keys=[related_indicator_id],
    )
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="correlations",
    )
    match_rule: Mapped[Optional["MatchRule"]] = relationship(
        "MatchRule",
        back_populates="correlations",
    )
    created_by: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="correlations",
        foreign_keys=[created_by_id],
    )
    reviewed_by: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[reviewed_by_id],
    )

    __table_args__ = (
        UniqueConstraint(
            "indicator_id", "related_indicator_id", "type",
            name="uq_correlation_indicators_type"
        ),
        Index("ix_correlation_indicator_status", "indicator_id", "status"),
        Index("ix_correlation_investigation_status", "investigation_id", "status"),
        Index("ix_correlation_type_confidence", "type", "confidence"),
        Index("ix_correlation_matched_at", "matched_at"),
    )

    def __repr__(self) -> str:
        return f"<Correlation(type={self.type}, confidence={self.confidence})>"


class MatchRule(BaseModel):
    """Match rule for automated correlation."""

    __tablename__ = "match_rules"

    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    type: Mapped[CorrelationType] = mapped_column(nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False, index=True)
    priority: Mapped[int] = mapped_column(default=0, nullable=False)

    # Rule configuration
    config: Mapped[str] = mapped_column(Text, nullable=False)  # JSON
    conditions: Mapped[str] = mapped_column(Text, nullable=False)  # JSON

    # Thresholds
    min_confidence: Mapped[float] = mapped_column(default=0.5, nullable=False)
    min_score: Mapped[float] = mapped_column(default=0.0, nullable=False)

    # Scope
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    indicator_types: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Statistics
    total_matches: Mapped[int] = mapped_column(default=0, nullable=False)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_duration_ms: Mapped[Optional[int]] = mapped_column(nullable=True)

    # Relationships
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="match_rules",  # Need to add to Investigation
    )
    created_by: Mapped["User"] = relationship("User")
    correlations: Mapped[List["Correlation"]] = relationship(
        "Correlation",
        back_populates="match_rule",
    )

    __table_args__ = (
        Index("ix_match_rule_type_active", "type", "is_active"),
        Index("ix_match_rule_investigation", "investigation_id"),
    )

    def __repr__(self) -> str:
        return f"<MatchRule(name={self.name}, type={self.type})>"
