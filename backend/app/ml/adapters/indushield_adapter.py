"""Adapter for INDUSHIELD's trained anomaly models, one per data type.

Each file holds a scikit-learn pipeline trained on normal activity only,
and two score thresholds. A record scores higher the less it looks like
that activity: above ``suspicious`` or ``attack`` it gets that label.

The score is not a probability, so ``confidence_score`` stays empty and
the score and thresholds are kept in ``raw_output``. To add the system
logs model, write its preparation function and add it to ``MODELS``.
"""

import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from app.core import config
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


def _number(record: Record, column: str) -> float:
    """Text that is not a number counts as 0, as it did in training."""

    value = record.get(column)

    try:
        number = float(value)
    except (TypeError, ValueError):
        try:
            # Packet tools often write flags as hex, for example 0x0018.
            number = float(int(value, 16))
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
    # The bundle's "num" list names 7 columns the saved pipeline was not
    # fitted on, so the pipeline's own list is the one to follow.
    pipe = bundle["pipe"]
    columns = list(pipe.feature_names_in_)
    scaler = pipe.named_steps["prep"].named_transformers_["num"]

    # Columns that were always 0 in training carry no information.
    _require(records, [
        column for column, variance in zip(columns, scaler.var_)
        if variance > 0
    ])

    return pd.DataFrame({
        column: [_number(record, column) for record in records]
        for column in columns
    })


def prepare_authorization(records: list[Record], bundle: dict) -> pd.DataFrame:
    # Most inputs summarise a user's recent history (user_events_1h,
    # new_dst, ...). They must arrive ready: how training computed them is
    # not known here, and a guess would give wrong results silently.
    _require(records, [*bundle["num"], *bundle["cat"]])

    for column in bundle["num"]:
        for record in records:
            try:
                float(record[column])
            except (TypeError, ValueError):
                raise MLRecordNotSupportedError(
                    f"{column} must be a number"
                ) from None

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


@dataclass(frozen=True)
class ModelSpec:
    name: str
    filenames: tuple[str, ...]
    prepare: Callable[[list[Record], dict], pd.DataFrame]


MODELS = {
    "traffic_logs": ModelSpec(
        "Traffic anomaly model (LOF)",
        ("traffic_model.joblib",),
        prepare_traffic,
    ),
    "iot_logs": ModelSpec(
        "IoT anomaly model (Isolation Forest)",
        ("iot_model.joblib",),
        prepare_iot,
    ),
    "authorization_logs": ModelSpec(
        "Authorization anomaly model (One-Class SVM)",
        ("auth_model.joblib", "auth_model (1).joblib"),
        prepare_authorization,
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

    for key in ("suspicious", "attack"):
        if not math.isfinite(bundle[key]):
            raise ValueError(f"{key} threshold must be finite")

    # The file's hash tells which training run made a stored prediction.
    return LoadedModel(spec, bundle, f"sha256:{file_sha256(path)[:12]}")


class IndushieldAdapter:
    model_name = "INDUSHIELD anomaly models"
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

        bundle = model.bundle
        frame = model.spec.prepare(records, bundle)
        scores = -bundle["pipe"].decision_function(frame)
        suspicious = float(bundle["suspicious"])
        attack = float(bundle["attack"])

        return [
            {
                "model_name": model.spec.name,
                "model_version": model.version,
                "prediction_label": (
                    "attack" if score > attack
                    else "suspicious" if score > suspicious
                    else "normal"
                ),
                "confidence_score": None,
                "raw_output": {
                    "anomaly_score": score,
                    "suspicious_threshold": suspicious,
                    "attack_threshold": attack,
                },
            }
            for score in map(float, scores)
        ]


def create_adapter() -> IndushieldAdapter:
    return IndushieldAdapter()
