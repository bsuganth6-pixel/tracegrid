"""Append-only audit log with SHA-256 hash chaining.

Deliberately does NOT inherit BaseModel: audit entries are immutable —
no updated_at, no soft delete, no update/delete endpoints.
entry_hash = SHA256(prev_hash | canonical_json(event fields))
"""

import hashlib
import json
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.user import User


GENESIS_HASH = "0" * 64


def compute_entry_hash(
    prev_hash: str,
    *,
    actor_id: Optional[uuid.UUID],
    event_type: str,
    subject_type: Optional[str],
    subject_id: Optional[uuid.UUID],
    investigation_id: Optional[uuid.UUID],
    metadata: Optional[dict[str, Any]] = None,
    created_at: Optional[datetime] = None,
) -> str:
    """Compute the hash-chain entry hash over canonical fields."""
    payload = {
        "prev_hash": prev_hash,
        "actor_id": str(actor_id) if actor_id else None,
        "event_type": event_type,
        "subject_type": subject_type,
        "subject_id": str(subject_id) if subject_id else None,
        "investigation_id": str(investigation_id) if investigation_id else None,
        "metadata": metadata or {},
        "created_at": created_at.isoformat() if created_at else None,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AuditLog(Base):
    """Tamper-evident, append-only audit entry."""

    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    # Actor / subject (subject is polymorphic; validated by writing service)
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    subject_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    subject_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        index=True,
    )
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Request context
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)

    metadata_: Mapped[Optional[str]] = mapped_column("metadata", Text, nullable=True)  # JSON

    # Hash chain
    prev_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default=GENESIS_HASH,
        server_default=GENESIS_HASH,
    )
    entry_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
    )

    # Relationships
    user: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="audit_logs",
        foreign_keys=[actor_id],
    )

    __table_args__ = (
        Index("ix_audit_event_created", "event_type", "created_at"),
        Index("ix_audit_subject", "subject_type", "subject_id"),
        Index("ix_audit_actor_created", "actor_id", "created_at"),
        Index("ix_audit_investigation_created", "investigation_id", "created_at"),
    )

    @classmethod
    def compute_hash(cls, prev_hash: str, **kwargs: Any) -> str:
        return compute_entry_hash(prev_hash, **kwargs)

    def verify(self) -> bool:
        """Recompute this entry's hash from its stored fields."""
        metadata = None
        if self.metadata_:
            try:
                metadata = json.loads(self.metadata_)
            except (TypeError, ValueError):
                return False
        expected = compute_entry_hash(
            self.prev_hash,
            actor_id=self.actor_id,
            event_type=self.event_type,
            subject_type=self.subject_type,
            subject_id=self.subject_id,
            investigation_id=self.investigation_id,
            metadata=metadata,
            created_at=self.created_at,
        )
        return expected == self.entry_hash

    def __repr__(self) -> str:
        return f"<AuditLog(event_type={self.event_type}, entry_hash={self.entry_hash[:12]}...)>"
