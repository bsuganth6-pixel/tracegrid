"""Indicator models with IndicatorType enum."""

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
    from app.models.investigation import Investigation
    from app.models.complaint import Complaint
    from app.models.correlation import Correlation
    from app.models.enrichment import EnrichmentResult
    from app.models.evidence import Evidence
    from app.models.risk import RiskSignal
    from app.models.monitoring import MonitoredIndicator


class IndicatorType(str, PyEnum):
    """Indicator type enum."""

    URL = "url"
    DOMAIN = "domain"
    HANDLE = "handle"
    UPI = "upi"
    IP_ADDRESS = "ip_address"
    EMAIL = "email"
    PHONE = "phone"
    BANK_ACCOUNT = "bank_account"
    CRYPTO_ADDRESS = "crypto_address"
    FILE_HASH = "file_hash"
    CVE = "cve"
    MALWARE_FAMILY = "malware_family"
    THREAT_ACTOR = "threat_actor"
    OTHER = "other"


class IndicatorStatus(str, PyEnum):
    """Indicator status enum."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    BLOCKED = "blocked"
    WHITELISTED = "whitelisted"
    EXPIRED = "expired"


class IndicatorConfidence(str, PyEnum):
    """Confidence level enum."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CONFIRMED = "confirmed"


class Indicator(BaseModel):
    """Indicator model for IOCs (Indicators of Compromise)."""

    __tablename__ = "indicators"

    type: Mapped[IndicatorType] = mapped_column(
        nullable=False,
        index=True,
    )
    value: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
        index=True,
    )
    normalized_value: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
        index=True,
    )
    status: Mapped[IndicatorStatus] = mapped_column(
        default=IndicatorStatus.ACTIVE,
        nullable=False,
        index=True,
    )
    confidence: Mapped[IndicatorConfidence] = mapped_column(
        default=IndicatorConfidence.MEDIUM,
        nullable=False,
    )

    # Context
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tags: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    metadata_: Mapped[Optional[str]] = mapped_column("metadata", Text, nullable=True)  # JSON

    # Source
    source: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    source_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Relationships
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    complaint_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("complaints.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Timing
    first_seen: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    last_seen: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    # Relationships
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="indicators",
    )
    complaint: Mapped[Optional["Complaint"]] = relationship(
        "Complaint",
        back_populates="indicators",
    )
    created_by: Mapped["User"] = relationship("User", back_populates="indicators")
    correlations: Mapped[List["Correlation"]] = relationship(
        "Correlation",
        back_populates="indicator",
        foreign_keys="Correlation.indicator_id",
    )
    related_correlations: Mapped[List["Correlation"]] = relationship(
        "Correlation",
        back_populates="related_indicator",
        foreign_keys="Correlation.related_indicator_id",
    )
    enrichment_results: Mapped[List["EnrichmentResult"]] = relationship(
        "EnrichmentResult",
        back_populates="indicator",
        cascade="all, delete-orphan",
    )
    evidence: Mapped[List["Evidence"]] = relationship(
        "Evidence",
        back_populates="indicator",
    )
    risk_signals: Mapped[List["RiskSignal"]] = relationship(
        "RiskSignal",
        back_populates="indicator",
    )
    monitored_indicators: Mapped[List["MonitoredIndicator"]] = relationship(
        "MonitoredIndicator",
        back_populates="indicator",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("type", "normalized_value", name="uq_indicator_type_value"),
        Index("ix_indicator_type_status", "type", "status"),
        Index("ix_indicator_investigation_type", "investigation_id", "type"),
        Index("ix_indicator_complaint_type", "complaint_id", "type"),
        Index("ix_indicator_first_seen", "first_seen"),
        Index("ix_indicator_last_seen", "last_seen"),
        Index("ix_indicator_expires_at", "expires_at"),
    )

    def __repr__(self) -> str:
        return f"<Indicator(type={self.type}, value={self.value[:50]})>"
