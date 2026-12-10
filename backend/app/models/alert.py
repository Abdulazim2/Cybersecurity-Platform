from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.sql import func

from app.database.connection import Base


class SecurityAlert(Base):
    """One alert per flagged prediction, triaged by the company's analysts."""

    __tablename__ = "security_alerts"

    id = Column(Integer, primary_key=True, index=True)

    company_id = Column(
        Integer, ForeignKey("companies.id"), nullable=False, index=True
    )
    factory_id = Column(
        Integer, ForeignKey("factories.id"), nullable=False, index=True
    )
    prediction_id = Column(
        Integer,
        ForeignKey("predictions.id"),
        nullable=False,
        unique=True,
    )

    # critical (attack) or warning (suspicious)
    severity = Column(String(20), nullable=False, index=True)

    # open, acknowledged, resolved or false_positive
    status = Column(
        String(20), nullable=False, default="open", index=True
    )

    # Last analyst decision, kept on the alert for quick reading.
    status_note = Column(Text, nullable=True)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at = Column(DateTime(timezone=True), nullable=True)


class AlertEvent(Base):
    """Audit trail: every status change on an alert, who made it and why."""

    __tablename__ = "security_alert_events"

    id = Column(Integer, primary_key=True, index=True)

    alert_id = Column(
        Integer,
        ForeignKey("security_alerts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    from_status = Column(String(20), nullable=True)
    to_status = Column(String(20), nullable=False)
    note = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
