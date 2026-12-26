"""Every alert, notification and record names its factory."""

from datetime import datetime

import pytest
from sqlalchemy import event

from app.models.factory import Factory
from app.models.factory_sensor import FactorySensor
from app.models.network_event import NetworkEvent
from app.models.notification import Notification
from app.models.user import User
from test_alerts import flag
from test_rbac import (  # noqa: F401
    TestingSessionLocal,
    make_headers,
    test_environment,
)


LISTS = (
    "/alerts/",
    "/notifications/",
    "/predictions/",
    "/network-events/",
    "/data-upload/",
    "/sensors/",
)


@pytest.fixture(autouse=True)
def older_accounts(test_environment):
    """Users only see notifications newer than their account, and SQLite
    stores whole seconds: a notification of the same second is hidden."""

    db = TestingSessionLocal()

    try:
        db.query(User).update({"created_at": datetime(2026, 1, 1)})
        db.commit()
    finally:
        db.close()


def update_factory(factory_id, **values):
    db = TestingSessionLocal()

    try:
        db.query(Factory).filter(Factory.id == factory_id).update(values)
        db.commit()
    finally:
        db.close()


def add_event_and_sensor(factory_id, number=0):
    db = TestingSessionLocal()

    try:
        db.add_all([
            NetworkEvent(
                factory_id=factory_id,
                source_ip="10.0.0.1",
                destination_ip="10.0.0.2",
                protocol="TCP",
            ),
            FactorySensor(
                factory_id=factory_id,
                name=f"Sensor {number}",
                token_hash=f"{factory_id}-{number}",
            ),
        ])
        db.commit()
    finally:
        db.close()


@pytest.mark.parametrize("path", LISTS)
def test_lists_name_the_factory_of_each_row(test_environment, path):
    client, data = test_environment
    headers = make_headers(data["admin_id"])
    expected = {
        data["factory_id"]: "North Plant",
        data["second_factory_id"]: "South Plant",
    }

    for key in ("factory_id", "second_factory_id"):
        flag(data, factory=key)
        add_event_and_sensor(data[key])
        update_factory(data[key], name=expected[data[key]])

    # A deactivated factory keeps its name on its records.
    update_factory(data["second_factory_id"], is_active=False)

    rows = client.get(path, headers=headers).json()
    names = {row["factory_id"]: row["factory_name"] for row in rows}

    assert names == expected


@pytest.mark.parametrize("path", LISTS)
def test_factory_names_need_no_query_per_row(test_environment, path):
    client, data = test_environment
    headers = make_headers(data["admin_id"])
    engine = TestingSessionLocal.kw["bind"]
    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    def count_queries():
        statements.clear()
        assert client.get(path, headers=headers).status_code == 200
        return len(statements)

    flag(data)
    add_event_and_sensor(data["factory_id"])
    event.listen(engine, "before_cursor_execute", capture)

    try:
        with_one_factory = count_queries()

        for number in range(3):
            created = client.post(
                "/factories/", headers=headers, json={"name": f"New {number}"}
            ).json()
            flag({**data, "new": created["id"]}, factory="new")
            add_event_and_sensor(created["id"])

        assert count_queries() == with_one_factory
    finally:
        event.remove(engine, "before_cursor_execute", capture)


def test_new_notification_message_names_the_factory(test_environment):
    client, data = test_environment

    update_factory(data["factory_id"], name="North Plant")
    flag(data)

    notification = client.get(
        "/notifications/", headers=make_headers(data["admin_id"])
    ).json()[0]

    assert "at North Plant." in notification["message"]
    assert "factory ID" not in notification["message"]


def test_old_notification_message_shows_the_name(test_environment):
    client, data = test_environment
    factory_id = data["factory_id"]

    flag(data)
    update_factory(factory_id, name="North Plant")
    stored = f"Detected 'attack' at factory ID {factory_id}. Prediction ID: 1."

    db = TestingSessionLocal()

    try:
        db.query(Notification).update({"message": stored})
        db.commit()

        notification = client.get(
            "/notifications/", headers=make_headers(data["admin_id"])
        ).json()[0]

        assert notification["message"] == (
            "Detected 'attack' at North Plant. Prediction ID: 1.")

        # Only the response changes, not the stored text.
        assert db.query(Notification.message).scalar() == stored
    finally:
        db.close()


def test_general_notification_has_no_factory(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        db.add(Notification(title="Notice", message="General message."))
        db.commit()
    finally:
        db.close()

    notification = client.get(
        "/notifications/", headers=make_headers(data["admin_id"])
    ).json()[0]

    assert notification["factory_id"] is None
    assert notification["factory_name"] is None
    assert notification["message"] == "General message."


def test_analyst_feedback_names_the_factory(test_environment):
    client, data = test_environment
    headers = make_headers(data["admin_id"])

    update_factory(data["factory_id"], name="North Plant")
    alert_id = flag(data)
    client.patch(
        f"/alerts/{alert_id}",
        headers=headers,
        json={"status": "resolved", "note": "Blocked"},
    )

    feedback = client.get("/alerts/feedback", headers=headers).json()

    assert feedback[0]["factory_name"] == "North Plant"
