# ML Model Integration Guide

This guide is for the ML team. The backend is ready: plugging in the
trained model means writing **one adapter file** and setting **one
environment variable**. No route, database or frontend change is needed.

## 1. How a prediction flows

```
POST /ml/predict {dataset_id, record_index}
  -> RBAC (backend)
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
            "explanation": {                        # dict or None, see 4.2
                "method": "shap",
                "base_value": 0.07,
                "contributions": [
                    {"feature": "Trate", "value": 4200, "contribution": 0.31},
                ],
            },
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

## 2.1 The current adapter

`indushield_adapter.py` serves one model per dataset type:

| Dataset type | File in `ML_MODELS_DIR` | A record must have |
|---|---|---|
| `traffic_logs` | `traffic_model.joblib` | the 12 connection columns in `TRAFFIC_REQUIRED` (TON_IoT / Zeek names); DNS, HTTP and SSL columns are optional |
| `iot_logs` | `iot_window_model_v2.joblib` | the 14 counts of a 5-second window, made from packets by `collector/iot_windows.py` |
| `authorization_logs` | `auth_model.joblib` | all 14 computed inputs (`recent_fails`, `user_events_1h`, ...) |
| `system_logs` | `system_logs_rf.joblib` (temporary, HDFS) | counts of the log events `E1` to `E29` in one block; events left out count as 0 |

A record without these columns gets a 422 that names them, and nothing is
saved. `GET /ml/status` lists the state of each model.

An adapter that sets `needs_data_type = True` is called as
`predict(records, data_type=...)`. To replace a model, change its
`ModelSpec` in `MODELS` and its preparation function; if its file uses other
classes, add them to the list in `app/ml/model_loader.py`. A data type whose
file is missing gets a 503.

The files are not in git because they contain training rows: copy them to
each machine.

## 3. Result contract (`MLInferenceResult`)

| Field | Type | Rules |
|---|---|---|
| `prediction_label` | str | required, 1–100 chars, not blank |
| `confidence_score` | float \| None | finite, real float (no strings/bools); range not enforced yet |
| `explanation` | dict \| None | stored as given in `Prediction.shap_explanation`; drawn as a chart when it has one of the shapes in 4.2 |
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
active factory, and overall; each prediction also carries
`threat_class`, `risk_score` and `risk_level`. The formula
(`backend/app/services/risk_service.py`) is:

| Step | Rule |
|---|---|
| Event | `risk = class weight x confidence` — attack 1.0, suspicious 0.5, normal 0. A missing or out-of-range confidence counts as 1.0. |
| Time | Risk halves every 6 hours; events older than the window are ignored. |
| Per model | For each factory and data type (traffic, IoT, system, authorization), keep the highest faded risk. |
| Factory | `1 - (1 - r_traffic)(1 - r_iot)(1 - r_system)(1 - r_auth)`: several models agreeing raise the risk. |
| Overall | The highest factory risk. |

Levels: low < 0.3 ≤ medium < 0.6 ≤ high < 0.85 ≤ critical.

**For the ML team:** give `confidence_score` as a probability in
`[0, 1]` (for example `predict_proba`, or a calibrated anomaly score),
otherwise every alert counts at full weight.

## 4.2 Explanations (SHAP)

All four models send one with each prediction, alerts first, because
explaining is slow: up to 500 per run for IoT and system logs, 200 for
traffic and authorization. Those two compare the record with a similar
normal one kept inside the model file (`app/ml/anomaly_explainer.py`).
The dashboard's plain names for features and results are in
`frontend/src/utils/modelText.ts`; add new ones there.

The dashboard draws each explanation as a bar chart: red bars push the
model toward its predicted label, blue bars push away from it, strongest
first (top 15). It accepts any of these shapes
(`backend/app/services/explanation_service.py`):

**Recommended**, one entry per feature for this prediction:

```python
{
    "method": "shap",                 # or "lime", ...
    "base_value": 0.07,               # optional: explainer.expected_value
    "contributions": [
        {"feature": "Trate", "value": 4200, "contribution": 0.31},
        {"feature": "Dport", "value": 502,  "contribution": 0.22},
        {"feature": "Proto", "value": "tcp", "contribution": -0.05},
    ],
    "summary": "optional plain-language reason for the analyst",
}
```

**Arrays**, straight from the shap library for one row:

```python
{
    "feature_names": list(X.columns),
    "shap_values": [float(v) for v in shap_values[i]],  # this row, target class
    "feature_values": [float(v) for v in X.iloc[i]],    # optional
    "base_value": float(explainer.expected_value),      # optional
}
```

**Flat mapping**: `{"Trate": 0.31, "Dport": 0.22}`.

Rules: contributions must be finite numbers (not strings or booleans);
feature names 1–100 characters; for a multi-class model give the SHAP
values **of the predicted class**. If `summary` is missing, the backend
writes one from the top three red features, for example
*Main reasons for 'attack': Trate = 4200 (+0.31), Dport = 502 (+0.22).*
Any other shape is still stored and shown as raw JSON.

## 5. Input records

Records are the uploaded rows as dicts. Keys are the dataset's column
names; values are strings or numbers as parsed from CSV/JSON. Dataset
types: `system_logs`, `traffic_logs`, `iot_logs`,
`authorization_logs`. Preprocessing (encoding, scaling, feature order)
belongs inside the adapter and must match training exactly.

**Live data.** Factory connections send records as they happen. Each
batch (up to 500 records) is passed to `predict` right after it is stored,
in a background task. Keep `predict` fast and safe to call often; a
failure is logged and the data is kept.

**Pseudonymized identifiers.** When the platform runs with
`PSEUDONYMIZATION_KEY` set (Law No. 151/2020), identifier fields arrive as
tokens, not real values:

| Dataset type | Fields | Example |
|---|---|---|
| `traffic_logs` | `source_ip`, `destination_ip` | `ip-5a66de2125ac` |
| `iot_logs` | `source_ip` | `ip-5a66de2125ac` |
| `authorization_logs` | `username`, `source_ip` | `user-8f3aebfdca22` |
| `system_logs` | IP addresses inside `message` | `... from ip-5a66de2125ac` |

The same value always gives the same token, so counts and
"seen before" features still work. Do not parse IP structure (subnets,
octets) as features; train on equally pseudonymized data or drop those
features. Every dataset says whether it was pseudonymized
(`pseudonymized: true`).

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
