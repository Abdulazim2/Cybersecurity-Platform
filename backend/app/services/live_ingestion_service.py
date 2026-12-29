"""Live data from factory connections.

A collector inside the factory sends small batches of records over HTTPS
(outbound only: the platform never connects into the factory network).
Each batch is checked exactly like an uploaded file, pseudonymized when a
key is set, and appended to the connection's live dataset for the current
UTC hour. When an ML model is configured, the new records are analysed in
the background, so alerts and risk follow the data within seconds.
"""

import logging
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone

from sqlalchemy.orm import Session, sessionmaker

from app.models.factory import Factory
from app.models.factory_sensor import FactorySensor
from app.models.network_event import NetworkEvent
from app.models.uploaded_dataset import UploadedDataset
from app.schemas.prediction import PredictionCreate
from app.services.data_ingestion_service import (
    DATASET_SCHEMAS,
    MAX_RECORDS,
    normalize_records,
)
from app.services.ml_inference_service import (
    MLModelNotConfiguredError,
    MLRecordNotSupportedError,
    get_model_adapter,
    run_inference,
    validate_inference_results,
)
from app.services.prediction_service import save_prediction_and_notification
from app.services.pseudonymization import get_pseudonymizer


logger = logging.getLogger(__name__)

MAX_BATCH_RECORDS = 500
MAX_BATCH_BYTES = 1_000_000
MAX_BATCHES_PER_MINUTE = 60
MAX_FIELDS_PER_RECORD = 100
MAX_FIELD_NAME_LENGTH = 100
MAX_TEXT_LENGTH = 4_000
MAX_INTEGER = 2_147_483_647

_SCALAR_TYPES = (str, int, float, bool, type(None))


class BatchRateLimiter:
    """At most ``limit`` batches per connection in any 60-second window.

    Kept in process memory, like the login limiter: use a shared store
    such as Redis when running several API workers.
    """

    def __init__(self, limit: int = MAX_BATCHES_PER_MINUTE, window: int = 60):
        self.limit = limit
        self.window = window
        self._batches: dict[int, deque] = {}
        self._lock = threading.Lock()

    def acquire(self, sensor_id: int) -> int:
        """Count a batch. Returns 0, or seconds to wait when over the limit."""

        now = time.monotonic()

        with self._lock:
            times = self._batches.setdefault(sensor_id, deque())

            while times and now - times[0] >= self.window:
                times.popleft()

            if len(times) >= self.limit:
                return max(1, int(self.window - (now - times[0])) + 1)

            times.append(now)
            return 0

    def reset(self) -> None:
        with self._lock:
            self._batches.clear()


batch_limiter = BatchRateLimiter()


def validate_batch(records, data_type: str) -> list[dict]:
    """Check a batch like an uploaded file; return normalized records."""

    if not isinstance(records, list) or not records:
        raise ValueError("records must be a non-empty list")

    if len(records) > MAX_BATCH_RECORDS:
        raise ValueError(
            f"A batch can hold at most {MAX_BATCH_RECORDS} records"
        )

    for number, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise ValueError(f"Record {number}: must be an object")

        if len(record) > MAX_FIELDS_PER_RECORD:
            raise ValueError(f"Record {number}: too many fields")

        for key, value in record.items():
            if (
                not isinstance(key, str)
                or not key.strip()
                or key.strip() != key
                or len(key) > MAX_FIELD_NAME_LENGTH
            ):
                raise ValueError(f"Record {number}: invalid field name")

            if not isinstance(value, _SCALAR_TYPES):
                raise ValueError(
                    f"Record {number}: {key} must be text, a number or empty"
                )

            if isinstance(value, float) and value != value:
                raise ValueError(f"Record {number}: {key} is not a number")

            if isinstance(value, str) and len(value) > MAX_TEXT_LENGTH:
                raise ValueError(f"Record {number}: {key} is too long")

    columns = list(dict.fromkeys(key for record in records for key in record))

    if data_type in DATASET_SCHEMAS:
        missing = [
            column for column in DATASET_SCHEMAS[data_type]["required"]
            if column not in columns
        ]

        if missing:
            raise ValueError(
                f"Missing required columns: {', '.join(missing)}"
            )

    return normalize_records(records, data_type, columns)


def _live_filename(sensor: FactorySensor, window_start: datetime) -> str:
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", sensor.name).strip("-")[:60]
    return f"live-{name or 'connection'}-{window_start:%Y%m%d-%H}00.json"


def _whole_number(*values) -> int | None:
    """The first usable value, within the database's integer range."""

    for value in values:
        try:
            return max(0, min(int(float(value)), MAX_INTEGER))
        except (TypeError, ValueError, OverflowError):
            continue

    return None


def network_event(factory_id: int, record: dict) -> NetworkEvent:
    """The Network Monitoring entry of one traffic record."""

    size = record.get("bytes_transferred")

    if size is None and None not in (
        record.get("src_bytes"), record.get("dst_bytes")
    ):
        size = (_whole_number(record["src_bytes"]) or 0) + (
            _whole_number(record["dst_bytes"]) or 0
        )

    return NetworkEvent(
        factory_id=factory_id,
        source_ip=record["source_ip"],
        destination_ip=record["destination_ip"],
        protocol=record["protocol"][:20],
        source_port=_whole_number(
            record.get("source_port"), record.get("src_port")
        ),
        destination_port=_whole_number(
            record.get("destination_port"), record.get("dst_port")
        ),
        packet_count=_whole_number(record["packet_count"]),
        bytes_transferred=_whole_number(size),
        duration=record.get("duration"),
        event_time=datetime.fromisoformat(record["timestamp"]),
    )


def store_batch(
    db: Session,
    sensor: FactorySensor,
    factory: Factory,
    records: list[dict],
    now: datetime | None = None,
) -> tuple[UploadedDataset, int]:
    """Append a validated batch; return the dataset and the first index.

    Batches of one connection are grouped per UTC hour, so analysts see a
    few datasets a day instead of thousands of tiny ones.
    """

    now = now or datetime.now(timezone.utc)
    window_start = now.replace(minute=0, second=0, microsecond=0)

    pseudonymizer = get_pseudonymizer(db)

    if pseudonymizer is not None:
        records = pseudonymizer.records(records, sensor.data_type)

    pseudonymized = pseudonymizer is not None

    # Lock the hour's dataset (PostgreSQL) so concurrent batches of the
    # same connection cannot overwrite each other.
    dataset = (
        db.query(UploadedDataset)
        .filter(
            UploadedDataset.sensor_id == sensor.id,
            UploadedDataset.live_window_start == window_start,
            UploadedDataset.pseudonymized.is_(pseudonymized),
            UploadedDataset.records_count + len(records) <= MAX_RECORDS,
        )
        .order_by(UploadedDataset.id.desc())
        .with_for_update()
        .first()
    )

    if dataset is None:
        dataset = UploadedDataset(
            factory_id=factory.id,
            uploaded_by=None,
            dataset_type=sensor.data_type,
            filename=_live_filename(sensor, window_start),
            records_count=0,
            columns=[],
            records=[],
            source="live",
            sensor_id=sensor.id,
            live_window_start=window_start,
            pseudonymized=pseudonymized,
        )
        db.add(dataset)

    existing = list(dataset.records or [])
    start_index = len(existing)

    # New lists, so SQLAlchemy sees the JSON change.
    dataset.records = existing + records
    dataset.columns = list(dict.fromkeys(
        list(dataset.columns or [])
        + [key for record in records for key in record]
    ))
    dataset.records_count = len(dataset.records)

    if sensor.data_type == "traffic_logs":
        db.add_all(network_event(factory.id, record) for record in records)

    sensor.records_received = (sensor.records_received or 0) + len(records)
    sensor.last_seen = now

    db.commit()
    db.refresh(dataset)

    return dataset, start_index


def model_is_configured(data_type: str) -> bool:
    try:
        adapter = get_model_adapter()
    except MLModelNotConfiguredError:
        return False

    if adapter is None:
        return False

    # Adapters with one model per data type may not cover this one.
    supports = getattr(adapter, "supports", None)
    return supports is None or supports(data_type)


def analyze_live_records(
    session_factory: sessionmaker,
    dataset_id: int,
    start_index: int,
    count: int,
) -> int:
    """Run the model on new live records and save the predictions.

    Runs after the response, so a slow model never slows the collector.
    Returns the number of predictions saved. Failures are logged by type
    only: messages may contain record data.
    """

    db = session_factory()

    try:
        dataset = db.get(UploadedDataset, dataset_id)

        if dataset is None:
            return 0

        records = list(dataset.records or [])[start_index:start_index + count]

        if not records:
            return 0

        try:
            results = validate_inference_results(
                run_inference(records, dataset.dataset_type),
                expected_count=len(records),
            )
        except MLModelNotConfiguredError:
            return 0
        except MLRecordNotSupportedError as error:
            # Names columns only, never record values.
            logger.warning(
                "Live records of dataset %s were not analysed: %s",
                dataset_id, error,
            )
            return 0
        except Exception as error:
            logger.error(
                "Live analysis failed for dataset %s: %s",
                dataset_id, type(error).__name__,
            )
            return 0

        saved = 0

        for offset, result in enumerate(results):
            try:
                save_prediction_and_notification(
                    db=db,
                    dataset=dataset,
                    prediction_data=PredictionCreate(
                        uploaded_dataset_id=dataset.id,
                        record_index=start_index + offset,
                        model_name=result.model_name,
                        model_version=result.model_version,
                        prediction_label=result.prediction_label,
                        confidence_score=result.confidence_score,
                        shap_explanation=result.explanation,
                        prediction_output=result.raw_output,
                    ),
                )
                saved += 1
            except Exception as error:
                logger.error(
                    "Could not save a live prediction for dataset %s: %s",
                    dataset_id, type(error).__name__,
                )

        return saved

    finally:
        db.close()
