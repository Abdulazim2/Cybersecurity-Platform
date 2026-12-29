import importlib
import logging
import threading
from typing import Any, Protocol, runtime_checkable

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator
)

from app.core import config


logger = logging.getLogger(__name__)


class MLModelNotConfiguredError(RuntimeError):
    """Raised when the ML model is not available for inference."""


class MLModelUnavailableError(MLModelNotConfiguredError):
    """Raised when a model is configured but could not be loaded."""


class MLDataTypeNotSupportedError(MLModelNotConfiguredError):
    """Raised when no trained model covers the dataset's data type."""


class MLRecordNotSupportedError(ValueError):
    """Raised when a record lacks what its model needs.

    The message is shown to the user: name columns, never record values.
    """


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


@runtime_checkable
class ModelAdapter(Protocol):
    """Interface the ML team's model adapter must implement.

    ``predict`` receives dataset records (dicts) and returns one
    ``MLInferenceResult``-shaped dict per record, in the same order.
    """

    model_name: str
    model_version: str | None

    def predict(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ...


class _AdapterState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.loaded = False
        self.adapter: ModelAdapter | None = None
        self.error_type: str | None = None


_state = _AdapterState()


def _load_adapter(spec: str) -> ModelAdapter:
    module_path, _, attribute = spec.partition(":")

    # config guarantees the module is inside the adapters package.
    module = importlib.import_module(module_path)
    factory = getattr(module, attribute)
    adapter = factory()

    if not isinstance(adapter, ModelAdapter):
        raise TypeError("Adapter does not implement ModelAdapter")

    name = getattr(adapter, "model_name", None)

    if not isinstance(name, str) or not name.strip():
        raise TypeError("Adapter model_name must be a non-empty string")

    return adapter


def get_model_adapter() -> ModelAdapter | None:
    """Load the configured adapter once and return it.

    Returns None when no adapter is configured. Raises
    MLModelUnavailableError when loading failed; the failure is cached
    so a broken model is not reloaded on every request.
    """

    spec = config.ML_MODEL_ADAPTER

    if spec is None:
        return None

    with _state.lock:
        if not _state.loaded:
            try:
                _state.adapter = _load_adapter(spec)
                _state.error_type = None
                logger.info(
                    "ML model adapter loaded: %s",
                    _state.adapter.model_name
                )

            except Exception as error:
                _state.adapter = None
                _state.error_type = type(error).__name__
                logger.exception("ML model adapter failed to load")

            _state.loaded = True

        if _state.adapter is None:
            raise MLModelUnavailableError(
                "The configured ML model could not be loaded."
            )

        return _state.adapter


def reset_model_adapter() -> None:
    """Forget the loaded adapter (used by tests and reloads)."""
    with _state.lock:
        _state.loaded = False
        _state.adapter = None
        _state.error_type = None


def get_ml_pipeline_status() -> dict:
    """Return the current ML pipeline readiness status."""

    try:
        adapter = get_model_adapter()

    except MLModelUnavailableError:
        return {
            "status": "error",
            "model_loaded": False,
            "message": "The configured ML model could not be loaded.",
            "model_name": None,
            "model_version": None
        }

    if adapter is None:
        return {
            "status": "not_configured",
            "model_loaded": False,
            "message": "The ML model has not been integrated yet.",
            "model_name": None,
            "model_version": None
        }

    pipeline_status = {
        "status": "ready",
        "model_loaded": True,
        "message": "The ML model is loaded and ready.",
        "model_name": adapter.model_name,
        "model_version": getattr(adapter, "model_version", None)
    }

    # An adapter with one model per data type also reports each of them.
    if hasattr(adapter, "describe_models"):
        models = adapter.describe_models()
        ready = sum(model["status"] == "ready" for model in models)
        pipeline_status["models"] = models
        pipeline_status["message"] = (
            f"{ready} of {len(models)} ML models are loaded and ready."
        )

    return pipeline_status


def run_inference(
    records: list[dict],
    data_type: str | None = None
) -> list[dict]:
    """Run model inference on prepared records through the adapter.

    ``data_type`` is the dataset's type; it is passed on to adapters
    that set ``needs_data_type`` because they hold one model per type.

    Model name and version are filled from the adapter when a result
    leaves them out. The output is still validated by the caller with
    ``validate_inference_results`` before anything is stored.
    """

    adapter = get_model_adapter()

    if adapter is None:
        raise MLModelNotConfiguredError(
            "ML inference is unavailable because no trained model "
            "is configured."
        )

    if getattr(adapter, "needs_data_type", False):
        results = adapter.predict(records, data_type=data_type)
    else:
        results = adapter.predict(records)

    if isinstance(results, list):
        for result in results:
            if isinstance(result, dict):
                result.setdefault("model_name", adapter.model_name)
                result.setdefault(
                    "model_version",
                    getattr(adapter, "model_version", None)
                )

    return results
