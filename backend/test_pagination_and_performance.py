"""Tests for bounded list pagination, the notifications query rewrite
and metadata-only dataset listing."""

import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event

from app.core.pagination import MAX_PAGE_SIZE
from app.models.network_event import NetworkEvent
from app.models.notification import Notification, NotificationRead
from app.models.user import User
from test_rbac import (  # noqa: F401
    TEST_ENGINE,
    TestingSessionLocal,
    create_rbac_test_dataset,
    create_rbac_test_prediction,
    make_headers,
    test_environment,
)


def seed_network_events(data, count, company_key="company1"):
    db = TestingSessionLocal()
    base = datetime(2026, 12, 1, tzinfo=timezone.utc)

    try:
        for index in range(count):
            db.add(NetworkEvent(
                company_id=data[f"{company_key}_id"],
                factory_id=data[f"{company_key}_factory_id"],
                source_ip=f"10.0.0.{index}",
                destination_ip="10.0.1.1",
                protocol="TCP",
                event_time=base + timedelta(minutes=index),
                created_at=base + timedelta(minutes=index),
            ))

        db.commit()

    finally:
        db.close()


def seed_notifications(data, count, user_key="admin_id"):
    """Create notifications visible to the given user, newest last."""
    db = TestingSessionLocal()

    try:
        user = db.get(User, data[user_key])
        start = user.created_at + timedelta(minutes=1)
        ids = []

        for index in range(count):
            notification = Notification(
                company_id=user.company_id,
                title=f"Alert {index}",
                message="Test alert",
                notification_type="warning",
                created_at=start + timedelta(minutes=index),
            )
            db.add(notification)
            db.flush()
            ids.append(notification.id)

        db.commit()
        return ids

    finally:
        db.close()


# ------------------------------------------------------------------
# Pagination
# ------------------------------------------------------------------

def test_network_events_are_paginated_with_total(test_environment):
    client, data = test_environment
    seed_network_events(data, 7)
    headers = make_headers(data["admin_id"])

    first = client.get("/network-events/?limit=3", headers=headers)
    second = client.get("/network-events/?limit=3&offset=3", headers=headers)
    last = client.get("/network-events/?limit=3&offset=6", headers=headers)

    assert first.status_code == 200
    assert first.headers["X-Total-Count"] == "7"
    assert len(first.json()) == 3
    assert len(second.json()) == 3
    assert len(last.json()) == 1

    ids = [e["id"] for page in (first, second, last) for e in page.json()]
    assert len(set(ids)) == 7  # no overlap, nothing missing

    # Newest first.
    times = [e["created_at"] for e in first.json()]
    assert times == sorted(times, reverse=True)


def test_pagination_total_respects_company_scope(test_environment):
    client, data = test_environment
    seed_network_events(data, 4, company_key="company1")
    seed_network_events(data, 5, company_key="company2")

    response = client.get(
        "/network-events/", headers=make_headers(data["admin_id"])
    )

    assert response.headers["X-Total-Count"] == "4"
    assert {e["company_id"] for e in response.json()} == {data["company1_id"]}


@pytest.mark.parametrize("query", [
    "limit=0",
    f"limit={MAX_PAGE_SIZE + 1}",
    "offset=-1",
    "limit=abc",
])
def test_invalid_pagination_is_rejected(test_environment, query):
    client, data = test_environment

    response = client.get(
        f"/network-events/?{query}", headers=make_headers(data["admin_id"])
    )

    assert response.status_code == 422


@pytest.mark.parametrize("path", [
    "/network-events/",
    "/predictions/",
    "/notifications/",
    "/data-upload/",
])
def test_list_endpoints_report_total_count(test_environment, path):
    client, data = test_environment

    response = client.get(path, headers=make_headers(data["admin_id"]))

    assert response.status_code == 200
    assert response.headers["X-Total-Count"] == "0"
    assert response.json() == []


def test_predictions_are_paginated(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        dataset = create_rbac_test_dataset(
            db, data["company1_id"], data["company1_factory_id"],
            data["admin_id"]
        )
        for _ in range(3):
            create_rbac_test_prediction(db, dataset)

    finally:
        db.close()

    response = client.get(
        "/predictions/?limit=2", headers=make_headers(data["analyst_id"])
    )

    assert response.headers["X-Total-Count"] == "3"
    assert len(response.json()) == 2


def test_cors_exposes_total_count_header(test_environment):
    client, data = test_environment

    response = client.get(
        "/network-events/",
        headers={
            **make_headers(data["admin_id"]),
            "Origin": "http://localhost:5173",
        },
    )

    exposed = response.headers.get("access-control-expose-headers", "")
    assert "x-total-count" in exposed.lower()


# ------------------------------------------------------------------
# Datasets list
# ------------------------------------------------------------------

def test_dataset_list_returns_metadata_without_records(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        for index in range(3):
            create_rbac_test_dataset(
                db, data["company1_id"], data["company1_factory_id"],
                data["admin_id"], filename=f"file{index}.csv"
            )

    finally:
        db.close()

    response = client.get(
        "/data-upload/?limit=2", headers=make_headers(data["admin_id"])
    )

    assert response.status_code == 200
    assert response.headers["X-Total-Count"] == "3"
    assert len(response.json()) == 2

    for item in response.json():
        assert "records" not in item
        assert item["records_count"] == 2


def test_dataset_list_does_not_load_records_column(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        create_rbac_test_dataset(
            db, data["company1_id"], data["company1_factory_id"],
            data["admin_id"]
        )

    finally:
        db.close()

    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(TEST_ENGINE, "before_cursor_execute", capture)

    try:
        response = client.get(
            "/data-upload/", headers=make_headers(data["admin_id"])
        )

    finally:
        event.remove(TEST_ENGINE, "before_cursor_execute", capture)

    assert response.status_code == 200
    dataset_selects = [
        s for s in statements
        if "FROM uploaded_datasets" in s and "count(" not in s.lower()
    ]
    assert dataset_selects
    # records_count is fine; the records and columns JSON must not load.
    heavy_column = re.compile(r"uploaded_datasets\.(records|columns)\b")
    assert not any(heavy_column.search(s) for s in dataset_selects)


# ------------------------------------------------------------------
# Notifications (single-query read state and unread count)
# ------------------------------------------------------------------

def mark_read(data, notification_id, user_key="admin_id"):
    db = TestingSessionLocal()

    try:
        db.add(NotificationRead(
            notification_id=notification_id,
            user_id=data[user_key],
            is_read=True,
            read_at=datetime.now(timezone.utc),
        ))
        db.commit()

    finally:
        db.close()


def test_notifications_read_state_and_unread_count(test_environment):
    client, data = test_environment
    ids = seed_notifications(data, 4)
    mark_read(data, ids[0])
    mark_read(data, ids[2])
    headers = make_headers(data["admin_id"])

    listed = client.get("/notifications/", headers=headers).json()
    count = client.get("/notifications/unread-count", headers=headers).json()

    read_state = {item["id"]: item["is_read"] for item in listed}
    assert read_state == {
        ids[0]: True, ids[1]: False, ids[2]: True, ids[3]: False
    }
    assert count == {"unread_count": 2}


def test_read_state_is_per_user(test_environment):
    client, data = test_environment
    ids = seed_notifications(data, 2)
    mark_read(data, ids[0], user_key="analyst_id")

    admin_count = client.get(
        "/notifications/unread-count", headers=make_headers(data["admin_id"])
    ).json()

    assert admin_count == {"unread_count": 2}


def test_notifications_pagination_keeps_read_state(test_environment):
    client, data = test_environment
    ids = seed_notifications(data, 5)
    mark_read(data, ids[0])  # oldest, so it lands on the last page
    headers = make_headers(data["admin_id"])

    page = client.get("/notifications/?limit=2&offset=4", headers=headers)

    assert page.headers["X-Total-Count"] == "5"
    assert [(n["id"], n["is_read"]) for n in page.json()] == [(ids[0], True)]


def test_notifications_list_uses_constant_number_of_queries(test_environment):
    client, data = test_environment
    seed_notifications(data, 30)
    headers = make_headers(data["admin_id"])

    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(TEST_ENGINE, "before_cursor_execute", capture)

    try:
        client.get("/notifications/", headers=headers)
        list_queries = len(statements)
        statements.clear()
        client.get("/notifications/unread-count", headers=headers)
        count_queries = len(statements)

    finally:
        event.remove(TEST_ENGINE, "before_cursor_execute", capture)

    # Auth lookups + count + page + one read-state query; never one per row.
    assert list_queries <= 8
    assert count_queries <= 6
