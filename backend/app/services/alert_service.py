"""Alert triage: one alert per flagged prediction and its status workflow.

    open ──> acknowledged ──> resolved
      │           │
      └───────────┴────────> false_positive
    resolved / false_positive ──> open   (reopen)

Resolving, marking a false positive and reopening need a note. Every change
is written to the alert's audit trail. Analyst verdicts (resolved = real
threat, false_positive = not a threat) are the feedback the ML team uses to
tune thresholds and retrain the models.
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.alert import AlertEvent, SecurityAlert
from app.models.prediction import Prediction
from app.models.user import User


STATUSES = ("open", "acknowledged", "resolved", "false_positive")

# An analyst has made a final decision on these alerts.
CLOSED_STATUSES = frozenset({"resolved", "false_positive"})

TRANSITIONS = {
    "open": {"acknowledged", "resolved", "false_positive"},
    "acknowledged": {"open", "resolved", "false_positive"},
    "resolved": {"open"},
    "false_positive": {"open"},
}

NOTE_REQUIRED = {"resolved", "false_positive", "open"}

MAX_NOTE_LENGTH = 1000


class AlertTransitionError(ValueError):
    """The requested status change is not allowed from the current status."""


class AlertNoteRequiredError(ValueError):
    """The requested status change needs a note explaining it."""


def create_alert_for_prediction(
    db: Session, prediction: Prediction, severity: str
) -> SecurityAlert:
    """Add an open alert for a flagged prediction (caller commits)."""

    alert = SecurityAlert(
        company_id=prediction.company_id,
        factory_id=prediction.factory_id,
        prediction_id=prediction.id,
        severity=severity,
        status="open",
    )
    db.add(alert)
    db.flush()

    db.add(AlertEvent(alert_id=alert.id, to_status="open"))

    return alert


def change_alert_status(
    db: Session,
    alert: SecurityAlert,
    new_status: str,
    note: str | None,
    user: User,
) -> SecurityAlert:
    """Apply one status change and record it; commits on success."""

    note = (note or "").strip() or None

    if new_status not in TRANSITIONS.get(alert.status, set()):
        raise AlertTransitionError(
            f"Cannot change an alert from '{alert.status}' to '{new_status}'"
        )

    if new_status in NOTE_REQUIRED and note is None:
        raise AlertNoteRequiredError(
            "A note is required to resolve, dismiss or reopen an alert"
        )

    previous = alert.status

    alert.status = new_status
    alert.status_note = note
    alert.updated_by = user.id
    alert.updated_at = datetime.now(timezone.utc)

    db.add(
        AlertEvent(
            alert_id=alert.id,
            user_id=user.id,
            from_status=previous,
            to_status=new_status,
            note=note,
        )
    )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(alert)

    return alert
