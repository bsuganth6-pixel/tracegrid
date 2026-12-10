"""EnrichmentJob, EnrichmentResult, EnrichmentProvider models."""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.investigation import Investigation
    from app.models.indicator import Indicator


class EnrichmentProvider(str, PyEnum):
    """Enrichment provider enum."""

    WHOIS = "whois"
    DNS = "dns"
    SHODAN = "shodan"
    VIRUSTOTAL = "virustotal"
    ABUSEIPDB = "abuseipdb"
    URLSCAN = "urlscan"
    GOOGLE_SAFE_BROWSING = "google_safe_browsing"
    ALIENVAULT_OTX = "alienvault_otx"
    HYBRID_ANALYSIS = "hybrid_analysis"
    CUSTOM = "custom"


class EnrichmentJobStatus(str, PyEnum):
    """Enrichment job status enum."""

    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"
    CANCELLED = "cancelled"


class EnrichmentJob(BaseModel):
    """Enrichment job for bulk indicator enrichment."""

    __tablename__ = "enrichment_jobs"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[EnrichmentJobStatus] = mapped_column(
        default=EnrichmentJobStatus.PENDING,
        nullable=False,
        index=True,
    )

    # Configuration
    providers: Mapped[str] = mapped_column(Text, nullable=False)  # JSON array of EnrichmentProvider
    indicator_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    options: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON

    # Progress
    total_indicators: Mapped[int] = mapped_column(default=0, nullable=False)
    processed_indicators: Mapped[int] = mapped_column(default=0, nullable=False)
    successful_indicators: Mapped[int] = mapped_column(default=0, nullable=False)
    failed_indicators: Mapped[int] = mapped_column(default=0, nullable=False)

    # Timing
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[Optional[int]] = mapped_column(nullable=True)

    # Error tracking
    error_log: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array

    # Ownership
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Relationships
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="enrichment_jobs",
    )
    created_by: Mapped["User"] = relationship("User", back_populates="enrichment_jobs")
    results: Mapped[List["EnrichmentResult"]] = relationship(
        "EnrichmentResult",
        back_populates="job",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_enrichment_job_status", "status"),
        Index("ix_enrichment_job_investigation", "investigation_id"),
        Index("ix_enrichment_job_created_by", "created_by_id"),
    )

    def __repr__(self) -> str:
        return f"<EnrichmentJob(name={self.name}, status={self.status})>"


class EnrichmentResultStatus(str, PyEnum):
    """Enrichment result status enum."""

    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"
    RATE_LIMITED = "rate_limited"
    NOT_FOUND = "not_found"


class EnrichmentResult(BaseModel):
    """Individual enrichment result for an indicator."""

    __tablename__ = "enrichment_results"

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("enrichment_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    indicator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("indicators.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[EnrichmentProvider] = mapped_column(nullable=False, index=True)
    status: Mapped[EnrichmentResultStatus] = mapped_column(
        default=EnrichmentResultStatus.SUCCESS,
        nullable=False,
        index=True,
    )

    # Result data
    data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    raw_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Metadata
    request_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    credits_used: Mapped[Optional[int]] = mapped_column(nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(nullable=True)

    # Timing
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    job: Mapped["EnrichmentJob"] = relationship("EnrichmentJob", back_populates="results")
    indicator: Mapped["Indicator"] = relationship("Indicator", back_populates="enrichment_results")

    __table_args__ = (
        UniqueConstraint("job_id", "indicator_id", "provider", name="uq_enrichment_result"),
        Index("ix_enrichment_result_indicator_provider", "indicator_id", "provider"),
        Index("ix_enrichment_result_status", "status"),
    )

    def __repr__(self) -> str:
        return f"<EnrichmentResult(provider={self.provider}, status={self.status})>"
