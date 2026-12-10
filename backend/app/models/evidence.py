"""Evidence, EvidenceType, VerificationStatus models."""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.investigation import Investigation
    from app.models.complaint import Complaint
    from app.models.indicator import Indicator


class EvidenceType(str, PyEnum):
    """Evidence type enum."""

    DOCUMENT = "document"
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    SCREENSHOT = "screenshot"
    LOG_FILE = "log_file"
    NETWORK_CAPTURE = "network_capture"
    MEMORY_DUMP = "memory_dump"
    DISK_IMAGE = "disk_image"
    EMAIL = "email"
    CHAT_LOG = "chat_log"
    TRANSACTION_RECORD = "transaction_record"
    WHOIS_RECORD = "whois_record"
    DNS_RECORD = "dns_record"
    SSL_CERTIFICATE = "ssl_certificate"
    MALWARE_SAMPLE = "malware_sample"
    SOURCE_CODE = "source_code"
    CONFIGURATION = "configuration"
    OTHER = "other"


class VerificationStatus(str, PyEnum):
    """Evidence verification status enum."""

    UNVERIFIED = "unverified"
    PENDING = "pending"
    VERIFIED = "verified"
    FAILED = "failed"
    TAMPERED = "tampered"
    EXPIRED = "expired"


class Evidence(BaseModel):
    """Evidence model for digital forensics and investigation artifacts."""

    __tablename__ = "evidence"

    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    type: Mapped[EvidenceType] = mapped_column(nullable=False, index=True)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        default=VerificationStatus.UNVERIFIED,
        nullable=False,
        index=True,
    )

    # File info
    file_name: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    file_size: Mapped[Optional[int]] = mapped_column(nullable=True)
    mime_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    file_hash_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    file_hash_md5: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    file_hash_sha1: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    storage_path: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    storage_provider: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Chain of custody
    collected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )
    collected_from: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    collection_method: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Verification
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )
    verification_method: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    verification_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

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
    indicator_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("indicators.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Metadata
    tags: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    metadata_: Mapped[Optional[str]] = mapped_column("metadata", Text, nullable=True)  # JSON

    # Relationships
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="evidence",
    )
    complaint: Mapped[Optional["Complaint"]] = relationship(
        "Complaint",
        back_populates="evidence",
    )
    indicator: Mapped[Optional["Indicator"]] = relationship(
        "Indicator",
        back_populates="evidence",
    )
    created_by: Mapped["User"] = relationship(
        "User",
        back_populates="evidence",
        foreign_keys=[created_by_id],
    )
    collected_by: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[collected_by_id],
    )
    verified_by: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[verified_by_id],
    )

    __table_args__ = (
        Index("ix_evidence_investigation_type", "investigation_id", "type"),
        Index("ix_evidence_complaint_type", "complaint_id", "type"),
        Index("ix_evidence_indicator_type", "indicator_id", "type"),
        Index("ix_evidence_verification_status", "verification_status"),
        Index("ix_evidence_file_hash", "file_hash_sha256"),
        Index("ix_evidence_collected_at", "collected_at"),
    )

    def __repr__(self) -> str:
        return f"<Evidence(title={self.title}, type={self.type}, status={self.verification_status})>"
