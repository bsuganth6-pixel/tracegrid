"""User, Role, Permission models with RBAC."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.investigation import Investigation, InvestigationMember
    from app.models.complaint import Complaint, ImportJob
    from app.models.indicator import Indicator
    from app.models.correlation import Correlation
    from app.models.enrichment import EnrichmentJob
    from app.models.evidence import Evidence
    from app.models.risk import RiskScore
    from app.models.review import ReviewDecision
    from app.models.notice import NoticeDraft
    from app.models.monitoring import MonitoredIndicator, Alert
    from app.models.audit import AuditLog


class Permission(BaseModel):
    """Permission model for fine-grained access control."""

    __tablename__ = "permissions"

    name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resource: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    is_system: Mapped[bool] = mapped_column(default=False, nullable=False)

    # Relationships
    roles: Mapped[List["RolePermission"]] = relationship(
        "RolePermission",
        back_populates="permission",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Permission(code={self.code})>"


class Role(BaseModel):
    """Role model for RBAC."""

    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_default: Mapped[bool] = mapped_column(default=False, nullable=False)
    priority: Mapped[int] = mapped_column(default=0, nullable=False)

    # Relationships
    permissions: Mapped[List["RolePermission"]] = relationship(
        "RolePermission",
        back_populates="role",
        cascade="all, delete-orphan",
    )
    users: Mapped[List["UserRole"]] = relationship(
        "UserRole",
        back_populates="role",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Role(code={self.code})>"


class RolePermission(BaseModel):
    """Association table for Role-Permission many-to-many."""

    __tablename__ = "role_permissions"

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("permissions.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Relationships
    role: Mapped["Role"] = relationship("Role", back_populates="permissions")
    permission: Mapped["Permission"] = relationship("Permission", back_populates="roles")

    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
        Index("ix_role_permission_role_id", "role_id"),
        Index("ix_role_permission_permission_id", "permission_id"),
    )


class User(BaseModel):
    """User model with authentication and profile fields."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )
    username: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC", nullable=False)
    locale: Mapped[str] = mapped_column(String(10), default="en", nullable=False)

    # Authentication fields
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False, index=True)
    is_verified: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_mfa_enabled: Mapped[bool] = mapped_column(default=False, nullable=False)
    mfa_secret: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    backup_codes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Security fields
    last_login_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_login_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    failed_login_attempts: Mapped[int] = mapped_column(default=0, nullable=False)
    locked_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    password_changed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Email verification
    email_verification_token: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    email_verification_expires: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Password reset
    password_reset_token: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    password_reset_expires: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    roles: Mapped[List["UserRole"]] = relationship(
        "UserRole",
        back_populates="user",
        foreign_keys="UserRole.user_id",
        cascade="all, delete-orphan",
    )
    investigations: Mapped[List["Investigation"]] = relationship(
        "Investigation",
        back_populates="owner",
        foreign_keys="Investigation.owner_id",
    )
    investigation_memberships: Mapped[List["InvestigationMember"]] = relationship(
        "InvestigationMember",
        back_populates="user",
        foreign_keys="InvestigationMember.user_id",
        cascade="all, delete-orphan",
    )
    complaints: Mapped[List["Complaint"]] = relationship(
        "Complaint",
        back_populates="created_by",
        foreign_keys="Complaint.created_by_id",
    )
    assigned_complaints: Mapped[List["Complaint"]] = relationship(
        "Complaint",
        back_populates="assigned_to",
        foreign_keys="Complaint.assigned_to_id",
    )
    import_jobs: Mapped[List["ImportJob"]] = relationship(
        "ImportJob",
        back_populates="created_by",
    )
    indicators: Mapped[List["Indicator"]] = relationship(
        "Indicator",
        back_populates="created_by",
    )
    correlations: Mapped[List["Correlation"]] = relationship(
        "Correlation",
        back_populates="created_by",
        foreign_keys="Correlation.created_by_id",
    )
    enrichment_jobs: Mapped[List["EnrichmentJob"]] = relationship(
        "EnrichmentJob",
        back_populates="created_by",
    )
    evidence: Mapped[List["Evidence"]] = relationship(
        "Evidence",
        back_populates="created_by",
        foreign_keys="Evidence.created_by_id",
    )
    risk_scores: Mapped[List["RiskScore"]] = relationship(
        "RiskScore",
        back_populates="created_by",
    )
    review_decisions: Mapped[List["ReviewDecision"]] = relationship(
        "ReviewDecision",
        back_populates="reviewer",
        foreign_keys="ReviewDecision.reviewer_id",
    )
    notice_drafts: Mapped[List["NoticeDraft"]] = relationship(
        "NoticeDraft",
        back_populates="created_by",
        foreign_keys="NoticeDraft.created_by_id",
    )
    monitored_indicators: Mapped[List["MonitoredIndicator"]] = relationship(
        "MonitoredIndicator",
        back_populates="created_by",
    )
    alerts: Mapped[List["Alert"]] = relationship(
        "Alert",
        back_populates="assigned_to",
        foreign_keys="Alert.assigned_to_id",
    )
    acknowledged_alerts: Mapped[List["Alert"]] = relationship(
        "Alert",
        back_populates="acknowledged_by",
        foreign_keys="Alert.acknowledged_by_id",
    )
    audit_logs: Mapped[List["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="user",
    )

    def __repr__(self) -> str:
        return f"<User(email={self.email}, username={self.username})>"

    def has_permission(self, permission_code: str) -> bool:
        """Check if user has a specific permission."""
        if self.is_superuser:
            return True
        for user_role in self.roles:
            if user_role.role.is_active:
                for role_perm in user_role.role.permissions:
                    if role_perm.permission.code == permission_code:
                        return True
        return False

    def has_role(self, role_code: str) -> bool:
        """Check if user has a specific role."""
        if self.is_superuser:
            return True
        return any(ur.role.code == role_code and ur.role.is_active for ur in self.roles)

    def get_permissions(self) -> List[str]:
        """Get all permission codes for user."""
        if self.is_superuser:
            return ["*"]
        permissions = set()
        for user_role in self.roles:
            if user_role.role.is_active:
                for role_perm in user_role.role.permissions:
                    permissions.add(role_perm.permission.code)
        return list(permissions)


class UserRole(BaseModel):
    """Association table for User-Role many-to-many."""

    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    assigned_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="roles", foreign_keys=[user_id])
    role: Mapped["Role"] = relationship("Role", back_populates="users")
    assigned_by: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[assigned_by_id],
    )

    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_role"),
        Index("ix_user_role_user_id", "user_id"),
        Index("ix_user_role_role_id", "role_id"),
        Index("ix_user_role_expires_at", "expires_at"),
    )

    @property
    def is_active(self) -> bool:
        """Check if role assignment is active."""
        if self.expires_at is None:
            return True
        return self.expires_at > datetime.utcnow()
