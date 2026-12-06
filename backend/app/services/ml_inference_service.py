from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator
)


class MLModelNotConfiguredError(RuntimeError):
    """Raised when the ML model is not available for inference."""


class MLInferenceOutputError(ValueError):
    """Raised when inference output does not match the backend contract."""


class MLInferenceResult(BaseModel):
    """
    Backend contract for one inference result.

    The trained model adapter must return one of these per input record.
    Field meanings that depend on the ML team's model are stored as given:

    - ``confidence_score`` must be a finite number, but no range is
      assumed until the model contract defines its meaning.
    - ``explanation`` is stored as-is in ``Prediction.shap_explanation``.
    - ``raw_output`` is stored as-is in ``Prediction.prediction_output``.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    model_name: str = Field(min_length=1, max_length=100)
    model_version: str | None = Field(default=None, max_length=50)
    prediction_label: str = Field(min_length=1, max_length=100)
    # strict: reject strings and booleans instead of coercing them.
    confidence_score: float | None = Field(default=None, strict=True)
    explanation: dict[str, Any] | None = None
    raw_output: dict[str, Any] | list[Any] | None = None

    @field_validator("model_name", "prediction_label")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Value cannot be blank")

        return value


def validate_inference_results(
    results: Any,
    expected_count: int
) -> list[MLInferenceResult]:
    """
    Validate raw inference output against the backend contract.

    Raises MLInferenceOutputError without echoing the raw output,
    so record data never reaches API responses or logs.
    """

    if not isinstance(results, list):
        raise MLInferenceOutputError("Inference output must be a list")

    if len(results) != expected_count:
        raise MLInferenceOutputError(
            "Inference output must contain exactly one result per record"
        )

    validated = []

    for result in results:
        if not isinstance(result, dict):
            raise MLInferenceOutputError(
                "Each inference result must be an object"
            )

        try:
            validated.append(MLInferenceResult.model_validate(result))

        except ValidationError as error:
            raise MLInferenceOutputError(
                "Inference result does not match the contract"
            ) from error

    return validated


def get_ml_pipeline_status() -> dict:
    """Return the current ML pipeline readiness status."""
    return {
        "status": "not_configured",
        "model_loaded": False,
        "message": "The ML model has not been integrated yet."
    }


def run_inference(records: list[dict]) -> list[dict]:
    """
    Run model inference on prepared records.

    This function will be implemented after the ML team provides
    the trained model and its preprocessing/inference contract.
    It must return one ``MLInferenceResult``-shaped dict per record.
    """
    raise MLModelNotConfiguredError(
        "ML inference is unavailable because no trained model is configured."
    )
