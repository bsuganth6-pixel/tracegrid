"""Complaint, ComplaintRow, ImportJob models."""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, func, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.investigation import Investigation
    from app.models.indicator import Indicator
    from app.models.evidence import Evidence


class ComplaintStatus(str, PyEnum):
    """Complaint status enum."""

    PENDING = "pending"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"
    ARCHIVED = "archived"


class ComplaintSource(str, PyEnum):
    """Complaint source enum."""

    MANUAL = "manual"
    EMAIL = "email"
    API = "api"
    WEB_FORM = "web_form"
    IMPORT = "import"
    WEBHOOK = "webhook"


class Complaint(BaseModel):
    """Complaint model."""

    __tablename__ = "complaints"

    reference_number: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[ComplaintStatus] = mapped_column(
        default=ComplaintStatus.PENDING,
        nullable=False,
        index=True,
    )
    source: Mapped[ComplaintSource] = mapped_column(
        default=ComplaintSource.MANUAL,
        nullable=False,
        index=True,
    )

    # Source reference
    source_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Complainant info
    complainant_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    complainant_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    complainant_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    complainant_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Assignment
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assigned_to_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Dates
    incident_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Metadata
    raw_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    tags: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    metadata_: Mapped[Optional[str]] = mapped_column("metadata", Text, nullable=True)  # JSON

    # Relationships
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="complaints",
    )
    assigned_to: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="assigned_complaints",
        foreign_keys=[assigned_to_id],
    )
    created_by: Mapped["User"] = relationship(
        "User",
        back_populates="complaints",
        foreign_keys=[created_by_id],
    )
    rows: Mapped[List["ComplaintRow"]] = relationship(
        "ComplaintRow",
        back_populates="complaint",
        cascade="all, delete-orphan",
    )
    indicators: Mapped[List["Indicator"]] = relationship(
        "Indicator",
        back_populates="complaint",
    )
    evidence: Mapped[List["Evidence"]] = relationship(
        "Evidence",
        back_populates="complaint",
    )

    __table_args__ = (
        Index("ix_complaint_status_source", "status", "source"),
        Index("ix_complaint_investigation_status", "investigation_id", "status"),
        Index("ix_complaint_assigned_status", "assigned_to_id", "status"),
        Index("ix_complaint_reported_at", "reported_at"),
    )

    def __repr__(self) -> str:
        return f"<Complaint(reference={self.reference_number}, status={self.status})>"


class ComplaintRow(BaseModel):
    """Individual row/record within a complaint (e.g., transaction, communication)."""

    __tablename__ = "complaint_rows"

    complaint_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("complaints.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    row_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)

    # Key fields
    date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    amount: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # Party information
    sender_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sender_account: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sender_bank: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipient_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipient_account: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipient_bank: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Communication fields
    platform: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    handle: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    message_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Digital indicators
    url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    upi_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Raw data
    raw_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON

    # Processing status
    is_processed: Mapped[bool] = mapped_column(default=False, nullable=False)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    extraction_errors: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array

    # Relationships
    complaint: Mapped["Complaint"] = relationship("Complaint", back_populates="rows")

    __table_args__ = (
        UniqueConstraint("complaint_id", "row_number", name="uq_complaint_row"),
        Index("ix_complaint_row_complaint_id", "complaint_id"),
        Index("ix_complaint_row_type", "row_type"),
        Index("ix_complaint_row_date", "date"),
    )

    def __repr__(self) -> str:
        return f"<ComplaintRow(complaint_id={self.complaint_id}, row={self.row_number})>"


class ImportJobStatus(str, PyEnum):
    """Import job status enum."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class ImportJob(BaseModel):
    """Import job for bulk complaint/indicator imports."""

    __tablename__ = "import_jobs"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[ImportJobStatus] = mapped_column(
        default=ImportJobStatus.PENDING,
        nullable=False,
        index=True,
    )

    # File info
    file_name: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(default=0, nullable=False)
    file_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    file_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Import config
    import_type: Mapped[str] = mapped_column(String(50), nullable=False)  # complaints, indicators, etc.
    mapping_config: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    options: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON

    # Progress
    total_rows: Mapped[int] = mapped_column(default=0, nullable=False)
    processed_rows: Mapped[int] = mapped_column(default=0, nullable=False)
    successful_rows: Mapped[int] = mapped_column(default=0, nullable=False)
    failed_rows: Mapped[int] = mapped_column(default=0, nullable=False)

    # Error tracking
    error_log: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    error_file_path: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Timing
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[Optional[int]] = mapped_column(nullable=True)

    # Ownership
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Relationships
    created_by: Mapped["User"] = relationship("User", back_populates="import_jobs")

    __table_args__ = (
        Index("ix_import_job_status", "status"),
        Index("ix_import_job_created_by", "created_by_id"),
        Index("ix_import_job_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<ImportJob(name={self.name}, status={self.status})>"
