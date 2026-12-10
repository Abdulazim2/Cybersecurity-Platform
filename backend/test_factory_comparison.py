"""Tests for the factory comparison: periods, trend and alert handling."""

from datetime import datetime, timedelta, timezone

import pytest

from app.models.alert import AlertEvent, SecurityAlert
from app.models.factory import Factory
from test_alerts import flag, patch
from test_rbac import (  # noqa: F401
    TestingSessionLocal,
    make_headers,
    test_environment,
)
from test_risk_scoring import add_prediction


def compare(client, user_id, query=""):
    response = client.get(
        f"/risk/comparison{query}", headers=make_headers(user_id)
    )
    assert response.status_code == 200, response.text
    return response.json()


def row(result, factory_id):
    return next(
        item for item in result["factories"]
        if item["factory_id"] == factory_id
    )


def seed(data, entries):
    """entries: (label, age) pairs for company1's factory."""

    db = TestingSessionLocal()

    try:
        for label, age in entries:
            add_prediction(
                db, data["company1_id"], data["company1_factory_id"],
                label, age=age,
            )
    finally:
        db.close()


def test_requires_authentication(test_environment):
    client, _ = test_environment

    assert client.get("/risk/comparison").status_code == 401


def test_periods_are_counted_separately(test_environment):
    client, data = test_environment
    day = timedelta(days=1)

    seed(data, [
        ("attack", timedelta(hours=1)),
        ("attack", 2 * day),
        ("suspicious", 3 * day),
        ("normal", day),
        ("normal", 2 * day),
        # previous 7-day period
        ("attack", 8 * day),
        ("suspicious", 10 * day),
        ("suspicious", 12 * day),
        # older than both periods
        ("attack", 20 * day),
    ])

    entry = row(
        compare(client, data["analyst_id"]), data["company1_factory_id"]
    )

    assert (entry["attacks"], entry["suspicious"]) == (2, 1)
    assert (entry["previous_attacks"], entry["previous_suspicious"]) == (1, 2)
    assert entry["predictions"] == 5
    assert entry["detection_rate"] == 0.6
    assert entry["risk_score"] > 0


def test_daily_trend_covers_the_period(test_environment):
    client, data = test_environment

    seed(data, [
        ("attack", timedelta(minutes=5)),
        ("suspicious", timedelta(minutes=10)),
        ("attack", timedelta(days=2, minutes=5)),
    ])

    result = compare(client, data["analyst_id"], "?days=3")
    trend = row(result, data["company1_factory_id"])["trend"]

    # Every UTC day touched by the period, oldest first, without gaps.
    dates = [datetime.fromisoformat(item["date"]).date() for item in trend]
    assert dates == sorted(dates)
    assert len(dates) in (3, 4)
    assert all(
        (later - earlier).days == 1
        for earlier, later in zip(dates, dates[1:])
    )

    assert sum(item["attacks"] for item in trend) == 2
    assert sum(item["suspicious"] for item in trend) == 1


def test_quiet_factory_has_empty_rates(test_environment):
    client, data = test_environment

    entry = row(
        compare(client, data["analyst_id"]), data["company1_factory_id"]
    )

    assert entry["predictions"] == 0
    assert entry["detection_rate"] is None
    assert entry["false_positive_rate"] is None
    assert entry["mean_hours_to_close"] is None
    assert entry["risk_level"] == "low"


def test_alert_handling_metrics(test_environment):
    client, data = test_environment
    admin = data["admin_id"]

    resolved_id = flag(data, "attack")
    dismissed_id = flag(data, "suspicious")
    reopened_id = flag(data, "attack")
    flag(data, "attack")  # stays open

    assert patch(client, admin, resolved_id, "resolved", "patched").status_code == 200
    assert patch(client, admin, dismissed_id, "false_positive", "test").status_code == 200
    assert patch(client, admin, reopened_id, "resolved", "done").status_code == 200
    assert patch(client, admin, reopened_id, "open", "came back").status_code == 200

    # The resolved alert took 4 hours, the dismissed one 2 hours.
    db = TestingSessionLocal()

    try:
        now = datetime.now(timezone.utc)

        for alert_id, hours in ((resolved_id, 4), (dismissed_id, 2)):
            alert = db.get(SecurityAlert, alert_id)
            alert.created_at = now - timedelta(hours=hours + 1)

            for event in db.query(AlertEvent).filter(
                AlertEvent.alert_id == alert_id,
                AlertEvent.to_status == alert.status,
            ):
                event.created_at = now - timedelta(hours=1)

        db.commit()
    finally:
        db.close()

    entry = row(compare(client, data["analyst_id"]), data["company1_factory_id"])

    assert entry["open_alerts"] == 2  # reopened + never handled
    assert entry["closed_alerts"] == 2  # the reopened one does not count
    assert entry["false_positives"] == 1
    assert entry["false_positive_rate"] == 0.5
    assert entry["mean_hours_to_close"] == pytest.approx(3.0, abs=0.01)
    # The dismissed detection is not counted as a detection.
    assert (entry["attacks"], entry["suspicious"]) == (3, 0)


def test_alerts_closed_before_the_period_are_left_out(test_environment):
    client, data = test_environment

    alert_id = flag(data, "attack")
    assert patch(client, data["admin_id"], alert_id, "resolved", "ok").status_code == 200

    db = TestingSessionLocal()

    try:
        old = datetime.now(timezone.utc) - timedelta(days=10)
        alert = db.get(SecurityAlert, alert_id)
        alert.created_at = old - timedelta(hours=1)

        for event in db.query(AlertEvent).filter(
            AlertEvent.alert_id == alert_id
        ):
            event.created_at = old

        db.commit()
    finally:
        db.close()

    entry = row(compare(client, data["analyst_id"]), data["company1_factory_id"])

    assert entry["closed_alerts"] == 0
    assert entry["mean_hours_to_close"] is None


def test_scoped_to_own_company(test_environment):
    client, data = test_environment

    flag(data, "attack", company="company2")

    own = compare(client, data["analyst_id"])
    factory_ids = {item["factory_id"] for item in own["factories"]}

    assert data["company2_factory_id"] not in factory_ids
    assert row(own, data["company1_factory_id"])["attacks"] == 0

    everything = compare(client, data["super_admin_id"])
    assert row(everything, data["company2_factory_id"])["attacks"] == 1


def test_inactive_factories_are_left_out(test_environment):
    client, data = test_environment

    db = TestingSessionLocal()

    try:
        db.get(Factory, data["company1_factory_id"]).is_active = False
        db.commit()
    finally:
        db.close()

    result = compare(client, data["analyst_id"])

    assert data["company1_factory_id"] not in {
        item["factory_id"] for item in result["factories"]
    }


@pytest.mark.parametrize("days", ["0", "91", "abc"])
def test_invalid_period_is_rejected(test_environment, days):
    client, data = test_environment

    response = client.get(
        f"/risk/comparison?days={days}",
        headers=make_headers(data["analyst_id"]),
    )

    assert response.status_code == 422
