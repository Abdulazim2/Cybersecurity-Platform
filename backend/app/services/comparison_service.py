"""Compare factories over a period, and against the period before it.

For each active factory:
- current risk score (same formula as the risk overview);
- detections (attacks, suspicious) in this period and the previous one of
  the same length, excluding detections marked as false positives;
- detection rate: flagged predictions / analysed predictions;
- a daily trend of detections (UTC days);
- alert handling: open now, closed in the period, false-positive share of
  closed alerts, and mean time to close (created -> resolved or dismissed).
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.models.alert import AlertEvent, SecurityAlert
from app.models.factory import Factory
from app.models.prediction import Prediction
from app.services.alert_service import CLOSED_STATUSES
from app.services.risk_service import (
    ATTACK_LABELS,
    SUSPICIOUS_LABELS,
    _as_utc,
    classify_label,
    get_risk_overview,
)


DEFAULT_DAYS = 7
MAX_DAYS = 90


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def get_factory_comparison(
    db: Session,
    company_id: int | None,
    days: int = DEFAULT_DAYS,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    previous_start = start - timedelta(days=days)

    risk = get_risk_overview(db, company_id=company_id, now=now)
    risk_by_factory = {item["factory_id"]: item for item in risk["factories"]}

    # One daily bucket per UTC day touched by the period.
    first_day = start.date()
    day_list = [
        first_day + timedelta(days=offset)
        for offset in range((now.date() - first_day).days + 1)
    ]

    factories_query = db.query(Factory).filter(Factory.is_active.is_(True))

    if company_id is not None:
        factories_query = factories_query.filter(
            Factory.company_id == company_id
        )

    rows = {
        factory.id: {
            "factory_id": factory.id,
            "factory_name": factory.name,
            "company_id": factory.company_id,
            "risk_score": risk_by_factory.get(factory.id, {}).get("score", 0.0),
            "risk_level": risk_by_factory.get(factory.id, {}).get(
                "level", "low"
            ),
            "predictions": 0,
            "attacks": 0,
            "suspicious": 0,
            "previous_attacks": 0,
            "previous_suspicious": 0,
            "trend": {day: [0, 0] for day in day_list},
            "open_alerts": 0,
            "closed_alerts": 0,
            "false_positives": 0,
            "close_hours": [],
        }
        for factory in factories_query.order_by(Factory.id).all()
    }

    def scoped(query, column):
        if company_id is not None:
            query = query.filter(column == company_id)
        return query

    # Analysed predictions in the period, per factory (counted in SQL).
    totals = scoped(
        db.query(Prediction.factory_id, func.count(Prediction.id))
        .filter(Prediction.created_at >= start, Prediction.created_at <= now)
        .group_by(Prediction.factory_id),
        Prediction.company_id,
    )

    for factory_id, count in totals.all():
        if factory_id in rows:
            rows[factory_id]["predictions"] = count

    # Flagged predictions in both periods, minus analyst-dismissed ones.
    flagged = scoped(
        db.query(
            Prediction.factory_id,
            Prediction.prediction_label,
            Prediction.created_at,
        )
        .outerjoin(SecurityAlert, SecurityAlert.prediction_id == Prediction.id)
        .filter(
            Prediction.created_at >= previous_start,
            Prediction.created_at <= now,
            (SecurityAlert.id.is_(None))
            | (SecurityAlert.status != "false_positive"),
            func.lower(func.trim(Prediction.prediction_label)).in_(
                sorted(ATTACK_LABELS | SUSPICIOUS_LABELS)
            ),
        ),
        Prediction.company_id,
    )

    for factory_id, label, created_at in flagged.all():
        row = rows.get(factory_id)

        if row is None:
            continue

        created_at = _as_utc(created_at)
        is_attack = classify_label(label) == "attack"

        if created_at >= start:
            row["attacks" if is_attack else "suspicious"] += 1
            bucket = row["trend"].get(created_at.date())
            if bucket is not None:
                bucket[0 if is_attack else 1] += 1
        else:
            row["previous_attacks" if is_attack else "previous_suspicious"] += 1

    # Alerts still waiting for an analyst.
    open_alerts = scoped(
        db.query(SecurityAlert.factory_id, func.count(SecurityAlert.id))
        .filter(SecurityAlert.status.notin_(sorted(CLOSED_STATUSES)))
        .group_by(SecurityAlert.factory_id),
        SecurityAlert.company_id,
    )

    for factory_id, count in open_alerts.all():
        if factory_id in rows:
            rows[factory_id]["open_alerts"] = count

    # Alerts closed in the period: the latest closing event of each alert
    # that is still closed, so a reopened alert does not count.
    closed_at = func.max(AlertEvent.created_at)
    closed = scoped(
        db.query(
            SecurityAlert.factory_id,
            SecurityAlert.status,
            SecurityAlert.created_at,
            closed_at,
        )
        .join(AlertEvent, AlertEvent.alert_id == SecurityAlert.id)
        .filter(
            SecurityAlert.status.in_(sorted(CLOSED_STATUSES)),
            AlertEvent.to_status == SecurityAlert.status,
        )
        .group_by(
            SecurityAlert.id,
            SecurityAlert.factory_id,
            SecurityAlert.status,
            SecurityAlert.created_at,
        )
        .having(closed_at >= start, closed_at <= now),
        SecurityAlert.company_id,
    )

    for factory_id, alert_status, created_at, closed_time in closed.all():
        row = rows.get(factory_id)

        if row is None:
            continue

        row["closed_alerts"] += 1

        if alert_status == "false_positive":
            row["false_positives"] += 1

        hours = (_as_utc(closed_time) - _as_utc(created_at)).total_seconds()
        row["close_hours"].append(max(hours, 0.0) / 3600)

    results = []

    for row in rows.values():
        flagged_now = row["attacks"] + row["suspicious"]
        close_hours = row.pop("close_hours")
        trend = row.pop("trend")

        results.append(
            {
                **row,
                "detection_rate": _rate(flagged_now, row["predictions"]),
                "false_positive_rate": _rate(
                    row["false_positives"], row["closed_alerts"]
                ),
                "mean_hours_to_close": (
                    round(sum(close_hours) / len(close_hours), 2)
                    if close_hours else None
                ),
                "trend": [
                    {"date": day, "attacks": counts[0], "suspicious": counts[1]}
                    for day, counts in trend.items()
                ],
            }
        )

    results.sort(
        key=lambda item: (
            -item["risk_score"],
            -(item["attacks"] + item["suspicious"]),
            item["factory_name"].lower(),
        )
    )

    return {
        "generated_at": now,
        "days": days,
        "period_start": start,
        "previous_period_start": previous_start,
        "factories": results,
    }
