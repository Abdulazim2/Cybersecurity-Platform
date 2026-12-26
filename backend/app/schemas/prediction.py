from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.services.explanation_service import normalize_explanation
from app.services.risk_service import classify_label, event_risk, risk_level


class PredictionCreate(BaseModel):
    uploaded_dataset_id: int = Field(gt=0)

    record_index: int | None = Field(default=None, ge=0)

    model_name: str = Field(min_length=1, max_length=100)

    model_version: str | None = Field(default=None, max_length=50)

    prediction_label: str | None = Field(default=None, max_length=100)

    confidence_score: float | None = None

    shap_explanation: dict[str, Any] | None = None

    prediction_output: dict[str, Any] | list[Any] | None = None

    @field_validator("model_name")
    @classmethod
    def normalize_model_name(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Model name cannot be empty")

        return value


class ExplanationContribution(BaseModel):
    feature: str
    contribution: float
    value: str | float | None


class Explanation(BaseModel):
    method: str
    base_value: float | None
    contributions: list[ExplanationContribution]
    omitted: int
    summary: str


class PredictionResponse(BaseModel):
    id: int

    factory_id: int
    factory_name: str
    uploaded_dataset_id: int

    record_index: int | None

    model_name: str
    model_version: str | None

    prediction_label: str | None
    confidence_score: float | None

    shap_explanation: dict[str, Any] | None
    prediction_output: dict[str, Any] | list[Any] | None

    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def threat_class(self) -> str | None:
        return classify_label(self.prediction_label)

    @computed_field
    @property
    def risk_score(self) -> float:
        return event_risk(self.prediction_label, self.confidence_score)

    @computed_field
    @property
    def risk_level(self) -> str:
        return risk_level(self.risk_score)

    @computed_field
    @property
    def explanation(self) -> Explanation | None:
        # Normalized for display; shap_explanation keeps the raw form.
        normalized = normalize_explanation(
            self.shap_explanation, self.prediction_label
        )

        return Explanation(**normalized) if normalized else None