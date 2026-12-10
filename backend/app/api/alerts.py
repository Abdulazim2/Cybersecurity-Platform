from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, is_super_admin, require_role
from app.core.pagination import Pagination, paginate, pagination_params
from app.models.alert import AlertEvent, SecurityAlert
from app.models.factory import Factory
from app.models.prediction import Prediction
from app.models.user import User
from app.schemas.alert import (
    AlertCounts,
    AlertDetail,
    AlertFeedback,
    AlertSeverity,
    AlertStatus,
    AlertStatusUpdate,
    AlertSummary,
)
from app.schemas.prediction import PredictionResponse
from app.services.alert_service import (
    STATUSES,
    AlertNoteRequiredError,
    AlertTransitionError,
    change_alert_status,
)
from app.services.risk_service import event_risk, risk_level


router = APIRouter(prefix="/alerts", tags=["Alerts"])

analyst = require_role("Admin", "Security Analyst")


def _scoped_alerts(db: Session, current_user: User):
    query = (
        db.query(SecurityAlert, Factory.name, Prediction)
        .join(Factory, Factory.id == SecurityAlert.factory_id)
        .join(Prediction, Prediction.id == SecurityAlert.prediction_id)
    )

    if not is_super_admin(current_user, db):
        query = query.filter(
            SecurityAlert.company_id == current_user.company_id
        )

    return query


def _summary(alert: SecurityAlert, factory_name: str, prediction) -> dict:
    score = event_risk(
        prediction.prediction_label, prediction.confidence_score
    )

    return {
        "id": alert.id,
        "company_id": alert.company_id,
        "factory_id": alert.factory_id,
        "factory_name": factory_name,
        "prediction_id": alert.prediction_id,
        "severity": alert.severity,
        "status": alert.status,
        "status_note": alert.status_note,
        "prediction_label": prediction.prediction_label,
        "model_name": prediction.model_name,
        "risk_score": score,
        "risk_level": risk_level(score),
        "created_at": alert.created_at,
        "updated_at": alert.updated_at,
    }


def _get_scoped_alert(db: Session, current_user: User, alert_id: int):
    row = (
        _scoped_alerts(db, current_user)
        .filter(SecurityAlert.id == alert_id)
        .first()
    )

    # Another company's alert looks the same as a missing one.
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found"
        )

    return row


@router.get("/", response_model=list[AlertSummary])
def list_alerts(
    response: Response,
    status_filter: AlertStatus | None = Query(default=None, alias="status"),
    severity: AlertSeverity | None = None,
    factory_id: int | None = Query(default=None, gt=0),
    pagination: Pagination = Depends(pagination_params),
    db: Session = Depends(get_db),
    current_user: User = Depends(analyst),
):
    query = _scoped_alerts(db, current_user)

    if status_filter is not None:
        query = query.filter(SecurityAlert.status == status_filter)

    if severity is not None:
        query = query.filter(SecurityAlert.severity == severity)

    if factory_id is not None:
        query = query.filter(SecurityAlert.factory_id == factory_id)

    query = query.order_by(
        SecurityAlert.created_at.desc(), SecurityAlert.id.desc()
    )

    return [_summary(*row) for row in paginate(query, pagination, response)]


@router.get("/counts", response_model=AlertCounts)
def count_alerts(
    db: Session = Depends(get_db),
    current_user: User = Depends(analyst),
):
    query = db.query(SecurityAlert.status, func.count(SecurityAlert.id))

    if not is_super_admin(current_user, db):
        query = query.filter(
            SecurityAlert.company_id == current_user.company_id
        )

    counts = dict(query.group_by(SecurityAlert.status).all())

    return {name: counts.get(name, 0) for name in STATUSES}


@router.get("/feedback", response_model=list[AlertFeedback])
def list_analyst_feedback(
    response: Response,
    pagination: Pagination = Depends(pagination_params),
    db: Session = Depends(get_db),
    current_user: User = Depends(analyst),
):
    """Analyst verdicts on closed alerts, for retraining the models."""

    query = (
        _scoped_alerts(db, current_user)
        .filter(SecurityAlert.status.in_(("resolved", "false_positive")))
        .order_by(SecurityAlert.updated_at.desc(), SecurityAlert.id.desc())
    )

    return [
        {
            "alert_id": alert.id,
            "prediction_id": prediction.id,
            "uploaded_dataset_id": prediction.uploaded_dataset_id,
            "record_index": prediction.record_index,
            "model_name": prediction.model_name,
            "model_version": prediction.model_version,
            "prediction_label": prediction.prediction_label,
            "confidence_score": prediction.confidence_score,
            "verdict": (
                "false_positive"
                if alert.status == "false_positive"
                else "true_positive"
            ),
            "note": alert.status_note,
            "decided_at": alert.updated_at,
        }
        for alert, _, prediction in paginate(query, pagination, response)
    ]


@router.get("/{alert_id}", response_model=AlertDetail)
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(analyst),
):
    alert, factory_name, prediction = _get_scoped_alert(
        db, current_user, alert_id
    )

    events = (
        db.query(AlertEvent, User.username)
        .outerjoin(User, User.id == AlertEvent.user_id)
        .filter(AlertEvent.alert_id == alert.id)
        .order_by(AlertEvent.created_at, AlertEvent.id)
        .all()
    )

    return {
        **_summary(alert, factory_name, prediction),
        "prediction": PredictionResponse.model_validate(prediction),
        "events": [
            {
                "id": event.id,
                "from_status": event.from_status,
                "to_status": event.to_status,
                "note": event.note,
                "user_id": event.user_id,
                "username": username,
                "created_at": event.created_at,
            }
            for event, username in events
        ],
    }


@router.patch("/{alert_id}", response_model=AlertSummary)
def update_alert_status(
    alert_id: int,
    update: AlertStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(analyst),
):
    alert, factory_name, prediction = _get_scoped_alert(
        db, current_user, alert_id
    )

    try:
        alert = change_alert_status(
            db, alert, update.status, update.note, current_user
        )
    except AlertTransitionError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(error)
        )
    except AlertNoteRequiredError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        )

    return _summary(alert, factory_name, prediction)
