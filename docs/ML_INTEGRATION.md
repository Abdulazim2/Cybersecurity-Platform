# ML Model Integration Guide

This guide is for the ML team. The backend is ready: plugging in the
trained model means writing **one adapter file** and setting **one
environment variable**. No route, database or frontend change is needed.

## 1. How a prediction flows

```
POST /ml/predict {dataset_id, record_index}
  -> RBAC + company scoping (backend)
  -> record = dataset.records[record_index]       (a dict: one CSV/JSON row)
  -> adapter.predict([record])                    (your code)
  -> validate against MLInferenceResult           (backend)
  -> save Prediction + Notification in one transaction
  -> severity from prediction_label               (prediction_evaluator.py)
```

## 2. Write the adapter

Copy `backend/app/ml/adapters/example_adapter.py` to a new file in the
same folder, e.g. `indushield_adapter.py`, and implement it:

```python
class IndushieldAdapter:
    model_name = "indushield-ids"      # required, non-empty
    model_version = "1.0.0"            # optional

    def __init__(self):
        # Load artifacts ONCE here (called at API startup).
        ...

    def predict(self, records: list[dict]) -> list[dict]:
        # Preprocess -> infer -> one result per record, same order.
        return [{
            "prediction_label": "attack",          # required
            "confidence_score": 0.97,              # float or None
            "explanation": {"top_features": {...}},# dict or None (SHAP)
            "raw_output": {"probabilities": {...}},# dict/list or None
        } for record in records]


def create_adapter():
    return IndushieldAdapter()
```

Enable it in `backend/.env` and restart the API:

```
ML_MODEL_ADAPTER=app.ml.adapters.indushield_adapter:create_adapter
```

Only modules inside `app.ml.adapters` are accepted.

## 3. Result contract (`MLInferenceResult`)

| Field | Type | Rules |
|---|---|---|
| `prediction_label` | str | required, 1–100 chars, not blank |
| `confidence_score` | float \| None | finite, real float (no strings/bools); range not enforced yet |
| `explanation` | dict \| None | stored as `Prediction.shap_explanation` |
| `raw_output` | dict \| list \| None | stored as `Prediction.prediction_output` |
| `model_name` | str | filled from the adapter if omitted |
| `model_version` | str \| None | filled from the adapter if omitted, ≤50 chars |

Any other key is **rejected** (`extra="forbid"`), and the request returns
500 "ML inference returned an invalid result" without saving anything.

## 4. Labels and alerts

Alerts are raised only from `prediction_label` (case-insensitive):

| Label | Notification |
|---|---|
| `malicious`, `attack`, `intrusion`, `threat`, `critical` | critical |
| `suspicious`, `anomaly`, `abnormal` | warning |
| anything else (e.g. `normal`) | none |

If the model uses other labels (for example attack families such as
`dos`, `mitm`), agree the mapping with the backend team and update the
label sets in `backend/app/services/risk_service.py` and their tests.
Alerts and risk scoring share these sets, so they cannot disagree.

## 4.1 Risk scoring

`GET /risk/overview?window_hours=72` returns a risk score for every
active factory and for the company; each prediction also carries
`threat_class`, `risk_score` and `risk_level`. The formula
(`backend/app/services/risk_service.py`) is:

| Step | Rule |
|---|---|
| Event | `risk = class weight x confidence` — attack 1.0, suspicious 0.5, normal 0. A missing or out-of-range confidence counts as 1.0. |
| Time | Risk halves every 6 hours; events older than the window are ignored. |
| Per model | For each factory and data type (traffic, IoT, system, authorization), keep the highest faded risk. |
| Factory | `1 - (1 - r_traffic)(1 - r_iot)(1 - r_system)(1 - r_auth)`: several models agreeing raise the risk. |
| Company | The highest factory risk. |

Levels: low < 0.3 ≤ medium < 0.6 ≤ high < 0.85 ≤ critical.

**For the ML team:** give `confidence_score` as a probability in
`[0, 1]` (for example `predict_proba`, or a calibrated anomaly score),
otherwise every alert counts at full weight.

## 5. Input records

Records are the uploaded rows as dicts. Keys are the dataset's column
names; values are strings or numbers as parsed from CSV/JSON. Dataset
types: `system_logs`, `traffic_logs`, `iot_logs`,
`authorization_logs`. Preprocessing (encoding, scaling, feature order)
belongs inside the adapter and must match training exactly.

## 6. Security rules

- Prefer safe formats (ONNX, safetensors, XGBoost/LightGBM JSON).
  `pickle`/`joblib` files run code when loaded; only load ones the team
  built itself, and record their SHA-256 alongside the version.
- Read artifact paths from your own env vars (e.g. `ML_MODEL_PATH`);
  never hard-code machine paths and never commit model files with data.
- Do not log raw records: they may contain sensitive plant data.
- Exceptions inside `predict` become a generic 500; load failures make
  `/ml/status` report `"error"` and `/ml/predict` return 503.

## 7. Check it

```powershell
cd backend
.\.venv-candidate\Scripts\python.exe -m pytest -q test_ml_adapter.py
```

Then start the API and call `GET /ml/status` (logged in): it should show
`"status": "ready"` with your model name and version.
