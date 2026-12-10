"""MonitoredIndicator, Observation, Alert models for continuous monitoring."""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.investigation import Investigation
    from app.models.indicator import Indicator


class MonitoredIndicatorStatus(str, PyEnum):
    """Monitoring status enum."""

    ACTIVE = "active"
    PAUSED = "paused"
    FAILED = "failed"


class ObservationStatus(str, PyEnum):
    """Observation result status enum."""

    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"


class AlertStatus(str, PyEnum):
    """Alert status enum."""

    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class AlertSeverity(str, PyEnum):
    """Alert severity enum."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class MonitoredIndicator(BaseModel):
    """Indicator registered for scheduled observation (Phase M)."""

    __tablename__ = "monitored_indicators"

    status: Mapped[MonitoredIndicatorStatus] = mapped_column(
        default=MonitoredIndicatorStatus.ACTIVE,
        nullable=False,
        index=True,
    )
    check_interval_seconds: Mapped[int] = mapped_column(
        Integer,
        default=3600,
        nullable=False,
    )
    options: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON

    # Scheduling
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    next_check_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    failure_count: Mapped[int] = mapped_column(default=0, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    indicator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("indicators.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Relationships
    indicator: Mapped["Indicator"] = relationship(
        "Indicator",
        back_populates="monitored_indicators",
    )
    investigation: Mapped[Optional["Investigation"]] = relationship(
        "Investigation",
        back_populates="monitored_indicators",
    )
    created_by: Mapped["User"] = relationship("User", back_populates="monitored_indicators")
    observations: Mapped[List["Observation"]] = relationship(
        "Observation",
        back_populates="monitored_indicator",
        cascade="all, delete-orphan",
        order_by="Observation.checked_at.desc()",
    )
    alerts: Mapped[List["Alert"]] = relationship(
        "Alert",
        back_populates="monitored_indicator",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_monitored_indicator_status_next_check", "status", "next_check_at"),
        Index("ix_monitored_indicator_indicator_status", "indicator_id", "status"),
        Index("ix_monitored_indicator_investigation_status", "investigation_id", "status"),
    )

    def __repr__(self) -> str:
        return f"<MonitoredIndicator(indicator_id={self.indicator_id}, status={self.status})>"


class Observation(BaseModel):
    """Single timestamped observation of a monitored indicator."""

    __tablename__ = "observations"

    status: Mapped[ObservationStatus] = mapped_column(
        default=ObservationStatus.SUCCESS,
        nullable=False,
        index=True,
    )
    changed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        server_default=func.false(),
    )

    # Result (JSON: DNS/cert/content diff vs previous observation)
    data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    monitored_indicator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("monitored_indicators.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Relationships
    monitored_indicator: Mapped["MonitoredIndicator"] = relationship(
        "MonitoredIndicator",
        back_populates="observations",
    )
    alerts: Mapped[List["Alert"]] = relationship(
        "Alert",
        back_populates="observation",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_observation_indicator_checked", "monitored_indicator_id", "checked_at"),
        Index("ix_observation_changed", "changed"),
    )

    def __repr__(self) -> str:
        return f"<Observation(status={self.status}, changed={self.changed})>"


class Alert(BaseModel):
    """Alert raised from a monitoring observation."""

    __tablename__ = "alerts"

    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[AlertStatus] = mapped_column(
        default=AlertStatus.OPEN,
        nullable=False,
        index=True,
    )
    severity: Mapped[AlertSeverity] = mapped_column(
        default=AlertSeverity.MEDIUM,
        nullable=False,
        index=True,
    )
    metadata_: Mapped[Optional[str]] = mapped_column("metadata", Text, nullable=True)  # JSON

    # Source
    monitored_indicator_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("monitored_indicators.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    observation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("observations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    investigation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Assignment / acknowledgement
    assigned_to_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    acknowledged_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    monitored_indicator: Mapped[Optional["MonitoredIndicator"]] = relationship(
        "MonitoredIndicator",
        back_populates="alerts",
    )
    observation: Mapped[Optional["Observation"]] = relationship(
        "Observation",
        back_populates="alerts",
    )
    investigation: Mapped[Optional["Investigation"]] = relationship("Investigation")
    assigned_to: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="alerts",
        foreign_keys=[assigned_to_id],
    )
    acknowledged_by: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="acknowledged_alerts",
        foreign_keys=[acknowledged_by_id],
    )

    __table_args__ = (
        Index("ix_alert_status_severity", "status", "severity"),
        Index("ix_alert_assigned_status", "assigned_to_id", "status"),
        Index("ix_alert_investigation_status", "investigation_id", "status"),
    )

    def __repr__(self) -> str:
        return f"<Alert(title={self.title[:50]}, status={self.status}, severity={self.severity})>"
