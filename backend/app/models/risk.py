"""RiskScore, RiskSignal, RiskBand, ScoreExplanation models."""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, func, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.investigation import Investigation
    from app.models.indicator import Indicator


class RiskBand(str, PyEnum):
    """Risk band enum."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"
    NONE = "none"


class RiskScore(BaseModel):
    """Risk score for an investigation or indicator."""

    __tablename__ = "risk_scores"

    # Score value (0-100)
    score: Mapped[float] = mapped_column(default=0.0, nullable=False)
    band: Mapped[RiskBand] = mapped_column(default=RiskBand.NONE, nullable=False, index=True)

    # Scope
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    indicator_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("indicators.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # Methodology
    methodology: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    methodology_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    factors: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    weights: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON

    # Details
    signals_count: Mapped[int] = mapped_column(default=0, nullable=False)
    max_signal_score: Mapped[float] = mapped_column(default=0.0, nullable=False)
    confidence: Mapped[float] = mapped_column(default=0.0, nullable=False)

    # Ownership
    created_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Timing
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="risk_scores",
    )
    indicator: Mapped[Optional["Indicator"]] = relationship("Indicator")
    created_by: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="risk_scores",
    )
    signals: Mapped[List["RiskSignal"]] = relationship(
        "RiskSignal",
        back_populates="risk_score",
        cascade="all, delete-orphan",
    )
    explanations: Mapped[List["ScoreExplanation"]] = relationship(
        "ScoreExplanation",
        back_populates="risk_score",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_risk_score_investigation_band", "investigation_id", "band"),
        Index("ix_risk_score_indicator_band", "indicator_id", "band"),
        Index("ix_risk_score_calculated_at", "calculated_at"),
        Index("ix_risk_score_band_score", "band", "score"),
    )

    def __repr__(self) -> str:
        return f"<RiskScore(score={self.score}, band={self.band})>"


class RiskSignalType(str, PyEnum):
    """Risk signal type enum."""

    THREAT_INTEL = "threat_intel"
    REPUTATION = "reputation"
    BEHAVIORAL = "behavioral"
    GEOGRAPHIC = "geographic"
    TEMPORAL = "temporal"
    INFRASTRUCTURE = "infrastructure"
    ATTRIBUTION = "attribution"
    VULNERABILITY = "vulnerability"
    MALWARE = "malware"
    PHISHING = "phishing"
    FRAUD = "fraud"
    COMPLIANCE = "compliance"
    CUSTOM = "custom"


class RiskSignalSeverity(str, PyEnum):
    """Risk signal severity enum."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class RiskSignal(BaseModel):
    """Individual risk signal contributing to a risk score."""

    __tablename__ = "risk_signals"

    risk_score_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_scores.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    indicator_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("indicators.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    type: Mapped[RiskSignalType] = mapped_column(nullable=False, index=True)
    severity: Mapped[RiskSignalSeverity] = mapped_column(nullable=False, index=True)
    score: Mapped[float] = mapped_column(default=0.0, nullable=False)
    weight: Mapped[float] = mapped_column(default=1.0, nullable=False)

    # Source
    source: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    provider: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Details
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    metadata_: Mapped[Optional[str]] = mapped_column("metadata", Text, nullable=True)  # JSON

    # Relationships
    risk_score: Mapped["RiskScore"] = relationship("RiskScore", back_populates="signals")
    indicator: Mapped[Optional["Indicator"]] = relationship(
        "Indicator",
        back_populates="risk_signals",
    )

    __table_args__ = (
        Index("ix_risk_signal_type_severity", "type", "severity"),
        Index("ix_risk_signal_indicator_type", "indicator_id", "type"),
    )

    def __repr__(self) -> str:
        return f"<RiskSignal(type={self.type}, severity={self.severity}, score={self.score})>"


class ScoreExplanation(BaseModel):
    """Explanation for a risk score factor."""

    __tablename__ = "score_explanations"

    risk_score_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_scores.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    factor: Mapped[str] = mapped_column(String(100), nullable=False)
    contribution: Mapped[float] = mapped_column(default=0.0, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON

    # Relationships
    risk_score: Mapped["RiskScore"] = relationship("RiskScore", back_populates="explanations")

    __table_args__ = (
        Index("ix_score_explanation_factor", "factor"),
    )

    def __repr__(self) -> str:
        return f"<ScoreExplanation(factor={self.factor}, contribution={self.contribution})>"
