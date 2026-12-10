"""NoticeDraft, NoticeTemplate, NoticeStatus models."""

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


class NoticeStatus(str, PyEnum):
    """Notice status enum."""

    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    ARCHIVED = "archived"


class NoticeType(str, PyEnum):
    """Notice type enum."""

    CEASE_AND_DESIST = "cease_and_desist"
    TAKEDOWN_REQUEST = "takedown_request"
    WARNING = "warning"
    INFORMATION_REQUEST = "information_request"
    LEGAL_NOTICE = "legal_notice"
    COMPLIANCE_NOTICE = "compliance_notice"
    CUSTOM = "custom"


class NoticeChannel(str, PyEnum):
    """Notice delivery channel enum."""

    EMAIL = "email"
    POSTAL = "postal"
    API = "api"
    PORTAL = "portal"
    FAX = "fax"
    IN_PERSON = "in_person"
    OTHER = "other"


class NoticeTemplate(BaseModel):
    """Notice template for reusable notice formats."""

    __tablename__ = "notice_templates"

    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    type: Mapped[NoticeType] = mapped_column(nullable=False, index=True)

    # Template content
    subject_template: Mapped[str] = mapped_column(Text, nullable=False)
    body_template: Mapped[str] = mapped_column(Text, nullable=False)

    # Variables
    variables: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON schema

    # Metadata
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False, index=True)
    is_system: Mapped[bool] = mapped_column(default=False, nullable=False)
    version: Mapped[int] = mapped_column(default=1, nullable=False)

    # Ownership
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Relationships
    created_by: Mapped["User"] = relationship("User")
    drafts: Mapped[List["NoticeDraft"]] = relationship(
        "NoticeDraft",
        back_populates="template",
    )

    __table_args__ = (
        Index("ix_notice_template_type_active", "type", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<NoticeTemplate(name={self.name}, type={self.type})>"


class NoticeDraft(BaseModel):
    """Notice draft for investigation communications."""

    __tablename__ = "notice_drafts"

    title: Mapped[str] = mapped_column(String(500), nullable=False)
    type: Mapped[NoticeType] = mapped_column(nullable=False, index=True)
    status: Mapped[NoticeStatus] = mapped_column(
        default=NoticeStatus.DRAFT,
        nullable=False,
        index=True,
    )

    # Content
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    attachments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array

    # Recipients
    recipients: Mapped[str] = mapped_column(Text, nullable=False)  # JSON array
    channels: Mapped[str] = mapped_column(Text, nullable=False)  # JSON array of NoticeChannel

    # Template
    template_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notice_templates.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Context
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reference_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)

    # Tracking
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_status: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    tracking_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Ownership
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    approved_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    sent_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Metadata
    metadata_: Mapped[Optional[str]] = mapped_column("metadata", Text, nullable=True)  # JSON

    # Relationships
    template: Mapped[Optional["NoticeTemplate"]] = relationship(
        "NoticeTemplate",
        back_populates="drafts",
    )
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="notice_drafts",
    )
    created_by: Mapped["User"] = relationship(
        "User",
        back_populates="notice_drafts",
        foreign_keys=[created_by_id],
    )
    approved_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[approved_by_id])
    sent_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[sent_by_id])

    __table_args__ = (
        Index("ix_notice_draft_investigation_status", "investigation_id", "status"),
        Index("ix_notice_draft_status_type", "status", "type"),
        Index("ix_notice_draft_created_by", "created_by_id"),
        Index("ix_notice_draft_reference", "reference_number"),
    )

    def __repr__(self) -> str:
        return f"<NoticeDraft(title={self.title}, type={self.type}, status={self.status})>"
