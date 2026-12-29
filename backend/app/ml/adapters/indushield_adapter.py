"""Adapter for INDUSHIELD's trained models, one per data type.

Traffic and authorization: a scikit-learn pipeline trained on normal
activity only, with two score thresholds. A record scores higher the less
it looks like that activity: above ``suspicious`` or ``attack`` it gets
that label. The score is not a probability, so ``confidence_score`` stays
empty.

IoT: a classifier trained on normal and attack traffic. Each record is a
5-second window made by ``collector/iot_windows.py``, and the model gives
the probability that it is an attack.

System logs (temporary, trained on the public HDFS logs): each record holds
how often each log event, E1 to E29, appeared in one block. It finds system
anomalies, which are not proven to be attacks, so its label is "anomaly".

Every result comes with a SHAP explanation: exact for the two classifiers,
and by comparison with a similar normal record for the two anomaly models
(see ``app/ml/anomaly_explainer.py``).
"""

import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import shap

from app.core import config
from app.ml import anomaly_explainer
from app.ml.model_loader import file_sha256, load_model_file
from app.services.ml_inference_service import (
    MLDataTypeNotSupportedError,
    MLRecordNotSupportedError,
)


logger = logging.getLogger(__name__)

Record = dict[str, Any]

DATA_TYPES = (
    "traffic_logs", "iot_logs", "authorization_logs", "system_logs"
)

# A record must have these. The other traffic columns describe DNS, HTTP,
# SSL and "weird" activity, and default to "-" or 0 as in the training data.
TRAFFIC_REQUIRED = (
    "dst_port", "proto", "service", "conn_state", "duration", "src_bytes",
    "dst_bytes", "missed_bytes", "src_pkts", "src_ip_bytes", "dst_pkts",
    "dst_ip_bytes",
)

PER_PACKET = "_per_packet"

# Explaining takes a few milliseconds per record, and an upload can hold
# 50,000. A live batch (500 at most) is always explained in full.
MAX_EXPLAINED = 500


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _require(records: list[Record], columns) -> None:
    missing = [
        column for column in columns
        if any(column not in record for record in records)
    ]

    if missing:
        raise MLRecordNotSupportedError(
            "The model needs columns this data does not have: "
            + ", ".join(missing)
        )


def _require_numbers(records: list[Record], columns) -> None:
    for column in columns:
        for record in records:
            try:
                float(record[column])
            except (TypeError, ValueError):
                raise MLRecordNotSupportedError(
                    f"{column} must be a number"
                ) from None


def _number(record: Record, column: str) -> float:
    """Text that is not a number counts as 0, as it did in training."""

    value = record.get(column)

    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0

    if math.isnan(number):
        return 0.0

    if math.isinf(number):
        raise MLRecordNotSupportedError(f"{column} must be a finite number")

    return number


def _port(record: Record, column: str) -> int:
    try:
        port = float(record[column])
    except (TypeError, ValueError):
        port = -1.0

    if not port.is_integer() or not 0 <= port <= 65535:
        raise MLRecordNotSupportedError(f"{column} must be a port number")

    return int(port)


def prepare_traffic(records: list[Record], bundle: dict) -> pd.DataFrame:
    aliased = []

    for record in records:
        record = dict(record)

        # The platform's own names for the same two fields.
        if "proto" not in record and not _is_empty(record.get("protocol")):
            record["proto"] = str(record["protocol"]).lower()

        if "dst_port" not in record and "destination_port" in record:
            record["dst_port"] = record["destination_port"]

        aliased.append(record)

    _require(aliased, TRAFFIC_REQUIRED)
    features = bundle["pipe"].named_steps["features"]

    data: dict[str, list] = {
        column: [_number(record, column) for record in aliased]
        for column in features.num_
    }

    for column in features.cat_:
        data[column] = [
            "-" if _is_empty(record.get(column)) else str(record[column])
            for record in aliased
        ]

    data["dst_port"] = [_port(record, "dst_port") for record in aliased]
    return pd.DataFrame(data)


def prepare_iot(records: list[Record], bundle: dict) -> pd.DataFrame:
    # "syn_per_packet" and the like are worked out here from the counts.
    features = bundle["features"]
    counts = [name for name in features if not name.endswith(PER_PACKET)]
    _require(records, counts)
    _require_numbers(records, counts)

    if any(_number(record, "packets") < 1 for record in records):
        raise MLRecordNotSupportedError("packets must be at least 1")

    frame = pd.DataFrame({
        name: [_number(record, name) for record in records]
        for name in counts
    })

    for name in features:
        if name.endswith(PER_PACKET):
            frame[name] = frame[name.removesuffix(PER_PACKET)] / frame["packets"]

    return frame[features]


def prepare_system(records: list[Record], bundle: dict) -> pd.DataFrame:
    features = bundle["features"]

    # Events that did not happen may be left out, but not all of them:
    # raw log text would otherwise be scored as an empty block.
    if any(
        not any(_number(record, name) > 0 for name in features)
        for record in records
    ):
        raise MLRecordNotSupportedError(
            "The model needs event counts this data does not have: "
            f"{features[0]} to {features[-1]}"
        )

    return pd.DataFrame({
        name: [_number(record, name) for record in records]
        for name in features
    })


def prepare_authorization(records: list[Record], bundle: dict) -> pd.DataFrame:
    # Most inputs summarise a user's recent history (user_events_1h,
    # new_dst, ...). They must arrive ready: how training computed them is
    # not known here, and a guess would give wrong results silently.
    _require(records, [*bundle["num"], *bundle["cat"]])

    _require_numbers(records, bundle["num"])

    data: dict[str, list] = {
        column: [_number(record, column) for record in records]
        for column in bundle["num"]
    }

    for column in bundle["cat"]:
        data[column] = [
            "?" if _is_empty(record[column]) else str(record[column])
            for record in records
        ]

    return pd.DataFrame(data)


def label_by_anomaly(
    frame: pd.DataFrame, bundle: dict, factors: anomaly_explainer.Factors
) -> list[dict]:
    suspicious = float(bundle["suspicious"])
    attack = float(bundle["attack"])

    scores = [float(score) for score in -bundle["pipe"].decision_function(frame)]
    labels = [
        "attack" if score > attack
        else "suspicious" if score > suspicious
        else "normal"
        for score in scores
    ]

    # Alerts first, then the rest in order, up to the limit.
    rows = sorted(range(len(labels)), key=lambda row: labels[row] == "normal")
    rows = rows[:anomaly_explainer.MAX_EXPLAINED]
    explanations = dict(zip(rows, anomaly_explainer.explain_anomalies(
        bundle, frame.iloc[rows], [labels[row] for row in rows], factors
    )))

    return [
        {
            "prediction_label": labels[row],
            "confidence_score": None,
            "raw_output": {
                "anomaly_score": score,
                "suspicious_threshold": suspicious,
                "attack_threshold": attack,
            },
            "explanation": explanations.get(row),
        }
        for row, score in enumerate(scores)
    ]


def label_traffic(frame: pd.DataFrame, bundle: dict) -> list[dict]:
    return label_by_anomaly(frame, bundle, anomaly_explainer.TRAFFIC)


def label_authorization(frame: pd.DataFrame, bundle: dict) -> list[dict]:
    return label_by_anomaly(frame, bundle, anomaly_explainer.AUTHORIZATION)


def explain_trees(
    model: Any, frame: pd.DataFrame, columns: list[int]
) -> list[dict | None]:
    """SHAP values of each row, for the class it was given.

    ``columns`` holds that class's position in the model's output. A failed
    explanation must not cost the prediction, so it is logged and left out.
    """

    try:
        explainer = shap.TreeExplainer(model)
        values = explainer.shap_values(frame, check_additivity=False)

        return [
            {
                "method": "shap",
                "base_value": float(explainer.expected_value[column]),
                "contributions": [
                    {
                        "feature": name,
                        "value": round(float(value), 4),
                        "contribution": float(contribution),
                    }
                    for name, value, contribution in zip(
                        frame.columns, row, values[index, :, column]
                    )
                    if contribution
                ],
            }
            for index, (row, column) in enumerate(
                zip(frame.to_numpy(), columns)
            )
        ]
    except Exception:
        logger.exception("Could not explain the predictions")
        return [None] * len(frame)


def label_by_probability(
    frame: pd.DataFrame, bundle: dict, alert: str = "attack"
) -> list[dict]:
    threshold = float(bundle["suspicious"])
    model = bundle["model"]
    # Threads cost more than they save on batches this small.
    model.n_jobs = 1
    attack_column = list(model.classes_).index(1)
    chances = [
        float(chance) for chance in model.predict_proba(frame)[:, attack_column]
    ]

    # Alerts first, then the rest in order, up to the limit.
    rows = sorted(
        range(len(chances)), key=lambda row: chances[row] <= threshold
    )[:MAX_EXPLAINED]
    explanations = dict(zip(rows, explain_trees(model, frame.iloc[rows], [
        attack_column if chances[row] > threshold else 1 - attack_column
        for row in rows
    ])))

    return [
        {
            "prediction_label": alert if chance > threshold else "normal",
            "confidence_score": chance if chance > threshold else 1 - chance,
            "raw_output": {
                f"{alert}_probability": chance,
                f"{alert}_threshold": threshold,
            },
            "explanation": explanations.get(row),
        }
        for row, chance in enumerate(chances)
    ]


def label_system(frame: pd.DataFrame, bundle: dict) -> list[dict]:
    return label_by_probability(frame, bundle, alert="anomaly")


@dataclass(frozen=True)
class ModelSpec:
    name: str
    filenames: tuple[str, ...]
    prepare: Callable[[list[Record], dict], pd.DataFrame]
    label: Callable[[pd.DataFrame, dict], list[dict]]
    thresholds: tuple[str, ...]


MODELS = {
    "traffic_logs": ModelSpec(
        "Traffic anomaly model (LOF)",
        ("traffic_model.joblib",),
        prepare_traffic,
        label_traffic,
        ("suspicious", "attack"),
    ),
    "iot_logs": ModelSpec(
        "IoT attack model (Random Forest)",
        ("iot_window_model_v2.joblib",),
        prepare_iot,
        label_by_probability,
        ("suspicious",),
    ),
    "authorization_logs": ModelSpec(
        "Authorization anomaly model (One-Class SVM)",
        ("auth_model.joblib", "auth_model (1).joblib"),
        prepare_authorization,
        label_authorization,
        ("suspicious", "attack"),
    ),
    "system_logs": ModelSpec(
        "System log anomaly model (Random Forest)",
        ("system_logs_rf.joblib",),
        prepare_system,
        label_system,
        ("suspicious",),
    ),
}


@dataclass(frozen=True)
class LoadedModel:
    spec: ModelSpec
    bundle: dict
    version: str


def _load(spec: ModelSpec, folder: Path) -> LoadedModel | None:
    path = next(
        (folder / name for name in spec.filenames if (folder / name).is_file()),
        None,
    )

    if path is None:
        return None

    bundle = load_model_file(path)

    if not isinstance(bundle, dict):
        # A bare classifier: its own input order and its usual 50% limit.
        bundle = {
            "model": bundle,
            "features": list(bundle.feature_names_in_),
            "suspicious": 0.5,
        }

    for key in spec.thresholds:
        if not math.isfinite(bundle[key]):
            raise ValueError(f"{key} threshold must be finite")

    # The file's hash tells which training run made a stored prediction.
    return LoadedModel(spec, bundle, f"sha256:{file_sha256(path)[:12]}")


class IndushieldAdapter:
    model_name = "INDUSHIELD models"
    model_version = "1"
    needs_data_type = True

    def __init__(self, folder: Path | None = None) -> None:
        folder = folder or config.ML_MODELS_DIR
        self._models: dict[str, LoadedModel] = {}
        self._states = dict.fromkeys(DATA_TYPES, "not_configured")

        for data_type, spec in MODELS.items():
            # One bad file must not take the other models down.
            try:
                model = _load(spec, folder)
            except Exception:
                logger.exception("Could not load the %s model", data_type)
                self._states[data_type] = "error"
                continue

            if model is not None:
                self._models[data_type] = model
                self._states[data_type] = "ready"

        if not self._models:
            raise RuntimeError("No trained model could be loaded")

    def supports(self, data_type: str | None) -> bool:
        return data_type in self._models

    def describe_models(self) -> list[dict[str, Any]]:
        return [
            {
                "data_type": data_type,
                "status": state,
                "model_name": (
                    MODELS[data_type].name if data_type in MODELS else None
                ),
                "model_version": (
                    self._models[data_type].version
                    if data_type in self._models else None
                ),
            }
            for data_type, state in self._states.items()
        ]

    def predict(
        self, records: list[Record], data_type: str | None = None
    ) -> list[dict[str, Any]]:
        model = self._models.get(data_type or "")

        if model is None:
            raise MLDataTypeNotSupportedError(
                "No model is available for this data type yet"
            )

        if not records:
            return []

        frame = model.spec.prepare(records, model.bundle)

        return [
            {
                "model_name": model.spec.name,
                "model_version": model.version,
                **result,
            }
            for result in model.spec.label(frame, model.bundle)
        ]


def create_adapter() -> IndushieldAdapter:
    return IndushieldAdapter()
