"""Risk scoring: one transparent formula for events, factories and the company.

The proposal requires a risk score per event, per factory and per company,
combining the outputs of the four detection models (traffic, IoT, system
logs, authorization logs). The rules are deliberately simple so an analyst
can recompute any score by hand:

1. Event risk = class weight x model confidence, in [0, 1].
   Attack weighs 1.0, Suspicious 0.5, Normal 0. A confidence outside
   [0, 1], or none, counts as 1.0 so an alert is never under-reported.
2. Each event's risk fades with age (half-life ``RISK_HALF_LIFE_HOURS``)
   and events older than the window are ignored.
3. Per factory and data type, the highest faded event risk is kept.
4. Factory risk combines the data types as independent evidence:
   1 - product(1 - type_risk). Two models flagging the same factory
   raise its risk above either one alone.
5. Company risk is the highest factory risk: the company is only as
   safe as its most exposed factory.

Detections an analyst marked as a false positive carry no risk.
"""

import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.alert import SecurityAlert
from app.models.factory import Factory
from app.models.prediction import Prediction
from app.models.uploaded_dataset import UploadedDataset


ATTACK_LABELS = frozenset(
    {"malicious", "attack", "intrusion", "threat", "critical"}
)
SUSPICIOUS_LABELS = frozenset({"suspicious", "anomaly", "abnormal"})
NORMAL_LABELS = frozenset({"normal", "benign"})

CLASS_WEIGHTS = {"attack": 1.0, "suspicious": 0.5, "normal": 0.0}

RISK_HALF_LIFE_HOURS = 6.0
DEFAULT_WINDOW_HOURS = 72
MAX_WINDOW_HOURS = 720

# Lower bound of each level, highest first.
RISK_LEVELS = (
    (0.85, "critical"),
    (0.6, "high"),
    (0.3, "medium"),
    (0.0, "low"),
)


def classify_label(label: str | None) -> str | None:
    """Map a model label to attack, suspicious or normal (None if unknown)."""

    value = (label or "").strip().lower()

    if value in ATTACK_LABELS:
        return "attack"

    if value in SUSPICIOUS_LABELS:
        return "suspicious"

    if value in NORMAL_LABELS:
        return "normal"

    return None


def event_risk(label: str | None, confidence: float | None) -> float:
    """Risk of one prediction, from its class and the model's confidence."""

    threat_class = classify_label(label)

    if threat_class is None:
        return 0.0

    if (
        confidence is None
        or not math.isfinite(confidence)
        or not 0.0 <= confidence <= 1.0
    ):
        confidence = 1.0

    return round(CLASS_WEIGHTS[threat_class] * confidence, 4)


def risk_level(score: float) -> str:
    for lower_bound, level in RISK_LEVELS:
        if score >= lower_bound:
            return level

    return "low"


def _as_utc(moment: datetime) -> datetime:
    # SQLite returns naive datetimes; the database stores UTC.
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)

    return moment


def decayed_risk(score: float, created_at: datetime, now: datetime) -> float:
    age_hours = max(
        (now - _as_utc(created_at)).total_seconds() / 3600, 0.0
    )

    return score * 0.5 ** (age_hours / RISK_HALF_LIFE_HOURS)


def combine_independent(scores) -> float:
    remaining = 1.0

    for score in scores:
        remaining *= 1.0 - score

    return 1.0 - remaining


def get_risk_overview(
    db: Session,
    company_id: int | None,
    window_hours: int = DEFAULT_WINDOW_HOURS,
    now: datetime | None = None,
) -> dict:
    """Risk per factory and for the company over the recent window.

    company_id=None covers every company (Super Admin view).
    """

    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=window_hours)

    factories_query = db.query(Factory).filter(Factory.is_active.is_(True))

    if company_id is not None:
        factories_query = factories_query.filter(
            Factory.company_id == company_id
        )

    factories = factories_query.order_by(Factory.id).all()

    # Only flagged predictions can carry risk; the label filter runs in SQL.
    flagged_labels = sorted(ATTACK_LABELS | SUSPICIOUS_LABELS)

    predictions_query = (
        db.query(
            Prediction.factory_id,
            Prediction.prediction_label,
            Prediction.confidence_score,
            Prediction.created_at,
            UploadedDataset.dataset_type,
        )
        .join(
            UploadedDataset,
            UploadedDataset.id == Prediction.uploaded_dataset_id,
        )
        .outerjoin(
            SecurityAlert, SecurityAlert.prediction_id == Prediction.id
        )
        .filter(
            Prediction.created_at >= cutoff,
            (SecurityAlert.id.is_(None))
            | (SecurityAlert.status != "false_positive"),
            func.lower(func.trim(Prediction.prediction_label)).in_(
                flagged_labels
            ),
        )
    )

    if company_id is not None:
        predictions_query = predictions_query.filter(
            Prediction.company_id == company_id
        )

    per_factory: dict[int, dict] = {
        factory.id: {
            "factory_id": factory.id,
            "factory_name": factory.name,
            "company_id": factory.company_id,
            "attacks": 0,
            "suspicious": 0,
            "last_detection_at": None,
            "type_risk": {},
        }
        for factory in factories
    }

    for factory_id, label, confidence, created_at, data_type in (
        predictions_query.all()
    ):
        entry = per_factory.get(factory_id)

        if entry is None:
            # Factory deactivated since the prediction was made.
            continue

        threat_class = classify_label(label)
        entry["attacks" if threat_class == "attack" else "suspicious"] += 1

        created_at = _as_utc(created_at)

        if (
            entry["last_detection_at"] is None
            or created_at > entry["last_detection_at"]
        ):
            entry["last_detection_at"] = created_at

        score = decayed_risk(event_risk(label, confidence), created_at, now)
        type_risk = entry["type_risk"]
        type_risk[data_type] = max(type_risk.get(data_type, 0.0), score)

    factory_results = []

    for entry in per_factory.values():
        type_risk = entry.pop("type_risk")
        score = round(combine_independent(type_risk.values()), 4)

        factory_results.append(
            {
                **entry,
                "score": score,
                "level": risk_level(score),
                "by_data_type": {
                    data_type: round(value, 4)
                    for data_type, value in sorted(type_risk.items())
                },
            }
        )

    factory_results.sort(
        key=lambda item: (-item["score"], item["factory_name"].lower())
    )

    company_score = max(
        (item["score"] for item in factory_results), default=0.0
    )

    return {
        "generated_at": now,
        "window_hours": window_hours,
        "half_life_hours": RISK_HALF_LIFE_HOURS,
        "company": {
            "score": company_score,
            "level": risk_level(company_score),
            "factories": len(factory_results),
            "factories_at_risk": sum(
                1 for item in factory_results
                if item["level"] in ("high", "critical")
            ),
            "attacks": sum(item["attacks"] for item in factory_results),
            "suspicious": sum(
                item["suspicious"] for item in factory_results
            ),
        },
        "factories": factory_results,
    }
