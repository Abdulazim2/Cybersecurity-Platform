from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.prediction import PredictionResponse
from app.services.alert_service import MAX_NOTE_LENGTH


AlertStatus = Literal["open", "acknowledged", "resolved", "false_positive"]
AlertSeverity = Literal["critical", "warning"]


class AlertSummary(BaseModel):
    id: int
    factory_id: int
    factory_name: str
    prediction_id: int
    severity: AlertSeverity
    status: AlertStatus
    status_note: str | None
    prediction_label: str | None
    model_name: str
    risk_score: float
    risk_level: str
    created_at: datetime
    updated_at: datetime | None


class AlertEventResponse(BaseModel):
    id: int
    from_status: AlertStatus | None
    to_status: AlertStatus
    note: str | None
    user_id: int | None
    username: str | None
    created_at: datetime


class AlertDetail(AlertSummary):
    prediction: PredictionResponse
    events: list[AlertEventResponse]


class AlertStatusUpdate(BaseModel):
    status: AlertStatus
    note: str | None = Field(default=None, max_length=MAX_NOTE_LENGTH)


class AlertCounts(BaseModel):
    open: int
    acknowledged: int
    resolved: int
    false_positive: int


class AlertFeedback(BaseModel):
    """One analyst verdict, for threshold tuning and model retraining."""

    alert_id: int
    factory_id: int
    factory_name: str
    prediction_id: int
    uploaded_dataset_id: int
    record_index: int | None
    model_name: str
    model_version: str | None
    prediction_label: str | None
    confidence_score: float | None
    verdict: Literal["true_positive", "false_positive"]
    note: str | None
    decided_at: datetime | None
