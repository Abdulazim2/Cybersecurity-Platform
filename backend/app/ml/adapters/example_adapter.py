"""Template for the ML team's model adapter.

Copy this file (for example to ``indushield_adapter.py``), implement
``predict`` and enable it with:

    ML_MODEL_ADAPTER=app.ml.adapters.indushield_adapter:create_adapter

This template is never loaded unless it is named in ML_MODEL_ADAPTER,
and it refuses to predict, so it cannot produce fake alerts.
"""

from typing import Any


class ExampleAdapter:
    # Shown by /ml/status and stored with every prediction.
    model_name = "example-model"
    model_version = "0.0.0"

    def __init__(self) -> None:
        # Load model artifacts here, once, at startup. Read paths from
        # your own environment variables (for example ML_MODEL_PATH).
        # Prefer safe formats (ONNX, safetensors, XGBoost JSON) over
        # pickle/joblib: loading a pickle runs code from the file.
        pass

    def predict(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Return one result per record, in the same order.

        Each result must match ``MLInferenceResult``:
          prediction_label  str, required (e.g. "normal", "attack")
          confidence_score  float or None
          explanation       dict or None (stored as the SHAP explanation)
          raw_output        dict, list or None (stored as-is)
          model_name / model_version are filled from this adapter
          when a result leaves them out.
        """
        raise NotImplementedError(
            "ExampleAdapter is a template; implement predict()"
        )


def create_adapter() -> ExampleAdapter:
    return ExampleAdapter()
