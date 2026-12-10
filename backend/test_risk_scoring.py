"""Tests for risk scoring: the event formula, aggregation per factory and
company, company scoping and the risk fields on predictions."""

import math
from datetime import datetime, timedelta, timezone

import pytest

from app.models.factory import Factory
from app.models.prediction import Prediction
from app.models.uploaded_dataset import UploadedDataset
from app.models.user import User
from app.services.risk_service import (
    RISK_HALF_LIFE_HOURS,
    classify_label,
    combine_independent,
    decayed_risk,
    event_risk,
    risk_level,
)
from test_rbac import (  # noqa: F401
    TestingSessionLocal,
    make_headers,
    test_environment,
)


# ---------------------------------------------------------------- formula


@pytest.mark.parametrize(
    "label, expected",
    [
        ("Attack", "attack"),
        (" malicious ", "attack"),
        ("anomaly", "suspicious"),
        ("SUSPICIOUS", "suspicious"),
        ("normal", "normal"),
        ("benign", "normal"),
        ("unknown-label", None),
        ("", None),
        (None, None),
    ],
)
def test_classify_label(label, expected):
    assert classify_label(label) == expected


@pytest.mark.parametrize(
    "label, confidence, expected",
    [
        ("attack", 0.9, 0.9),
        ("suspicious", 0.8, 0.4),
        ("normal", 0.99, 0.0),
        ("unknown-label", 0.99, 0.0),
        # Missing or out-of-range confidence never lowers an alert.
        ("attack", None, 1.0),
        ("attack", 95.0, 1.0),
        ("suspicious", -0.2, 0.5),
        ("attack", math.nan, 1.0),
    ],
)
def test_event_risk(label, confidence, expected):
    assert event_risk(label, confidence) == pytest.approx(expected)


@pytest.mark.parametrize(
    "score, level",
    [
        (0.0, "low"),
        (0.29, "low"),
        (0.3, "medium"),
        (0.59, "medium"),
        (0.6, "high"),
        (0.85, "critical"),
        (1.0, "critical"),
    ],
)
def test_risk_level_boundaries(score, level):
    assert risk_level(score) == level


def test_risk_halves_every_half_life():
    now = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    created = now - timedelta(hours=RISK_HALF_LIFE_HOURS)

    assert decayed_risk(0.8, created, now) == pytest.approx(0.4)
    # Naive timestamps (SQLite) are read as UTC.
    assert decayed_risk(
        0.8, created.replace(tzinfo=None), now
    ) == pytest.approx(0.4)


def test_independent_evidence_combines():
    assert combine_independent([]) == 0.0
    assert combine_independent([0.5, 0.5]) == pytest.approx(0.75)
    assert combine_independent([0.9]) == pytest.approx(0.9)


# ---------------------------------------------------------------- API


def add_prediction(
    db,
    company_id,
    factory_id,
    label,
    confidence=1.0,
    data_type="traffic_logs",
    age=timedelta(0),
    uploaded_by=None,
):
    if uploaded_by is None:
        uploaded_by = db.query(User.id).filter(
            User.company_id == company_id
        ).order_by(User.id).limit(1).scalar()

    dataset = UploadedDataset(
        company_id=company_id,
        factory_id=factory_id,
        uploaded_by=uploaded_by,
        dataset_type=data_type,
        filename=f"{data_type}.csv",
        records_count=1,
        columns=["value"],
        records=[{"value": 1}],
    )
    db.add(dataset)
    db.flush()

    db.add(
        Prediction(
            company_id=company_id,
            factory_id=factory_id,
            uploaded_dataset_id=dataset.id,
            record_index=0,
            model_name="Test Model",
            prediction_label=label,
            confidence_score=confidence,
            created_at=datetime.now(timezone.utc) - age,
        )
    )
    db.commit()


def get_overview(client, user_id, query=""):
    response = client.get(
        f"/risk/overview{query}", headers=make_headers(user_id)
    )
    assert response.status_code == 200, response.text
    return response.json()


def factory_entry(overview, factory_id):
    return next(
        item for item in overview["factories"]
        if item["factory_id"] == factory_id
    )


def test_risk_overview_requires_authentication(test_environment):
    client, _ = test_environment

    assert client.get("/risk/overview").status_code == 401


def test_quiet_factory_has_zero_risk(test_environment):
    client, data = test_environment

    overview = get_overview(client, data["analyst_id"])
    entry = factory_entry(overview, data["company1_factory_id"])

    assert entry["score"] == 0.0
    assert entry["level"] == "low"
    assert overview["company"]["score"] == 0.0
    assert overview["window_hours"] == 72


def test_models_on_different_data_combine(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        company, factory = data["company1_id"], data["company1_factory_id"]
        add_prediction(db, company, factory, "attack", 0.8, "traffic_logs")
        add_prediction(db, company, factory, "suspicious", 1.0, "iot_logs")
        # Same data type: only the highest event counts.
        add_prediction(db, company, factory, "attack", 0.3, "traffic_logs")
        # Normal predictions carry no risk.
        add_prediction(db, company, factory, "normal", 0.99, "system_logs")

    finally:
        db.close()

    overview = get_overview(client, data["analyst_id"])
    entry = factory_entry(overview, data["company1_factory_id"])

    # 1 - (1 - 0.8) * (1 - 0.5) = 0.9
    assert entry["score"] == pytest.approx(0.9, abs=1e-3)
    assert entry["level"] == "critical"
    assert entry["attacks"] == 2
    assert entry["suspicious"] == 1
    assert entry["by_data_type"] == pytest.approx(
        {"iot_logs": 0.5, "traffic_logs": 0.8}, abs=1e-3
    )
    assert entry["last_detection_at"] is not None

    company = overview["company"]
    assert company["score"] == pytest.approx(0.9, abs=1e-3)
    assert company["factories_at_risk"] == 1
    assert company["attacks"] == 2


def test_old_detections_fade_and_expire(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        company, factory = data["company1_id"], data["company1_factory_id"]
        add_prediction(
            db, company, factory, "attack", 1.0,
            age=timedelta(hours=RISK_HALF_LIFE_HOURS),
        )
        add_prediction(
            db, company, factory, "attack", 1.0, "iot_logs",
            age=timedelta(hours=100),
        )

    finally:
        db.close()

    entry = factory_entry(
        get_overview(client, data["analyst_id"]),
        data["company1_factory_id"],
    )

    # Faded by one half-life; the 100-hour-old event is outside 72 h.
    assert entry["score"] == pytest.approx(0.5, abs=1e-3)
    assert entry["attacks"] == 1

    wide = factory_entry(
        get_overview(client, data["analyst_id"], "?window_hours=168"),
        data["company1_factory_id"],
    )
    assert wide["attacks"] == 2


def test_risk_is_scoped_to_own_company(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        add_prediction(
            db, data["company2_id"], data["company2_factory_id"], "attack"
        )

    finally:
        db.close()

    analyst_view = get_overview(client, data["analyst_id"])
    factory_ids = {item["factory_id"] for item in analyst_view["factories"]}

    assert data["company2_factory_id"] not in factory_ids
    assert analyst_view["company"]["score"] == 0.0

    super_view = get_overview(client, data["super_admin_id"])
    entry = factory_entry(super_view, data["company2_factory_id"])

    assert entry["score"] == pytest.approx(1.0, abs=1e-3)
    # Riskiest factory first.
    assert super_view["factories"][0]["factory_id"] == (
        data["company2_factory_id"]
    )


def test_inactive_factories_are_left_out(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        factory = db.get(Factory, data["company1_factory_id"])
        factory.is_active = False
        db.commit()

    finally:
        db.close()

    overview = get_overview(client, data["analyst_id"])

    assert overview["factories"] == []
    assert overview["company"]["factories"] == 0


@pytest.mark.parametrize("window", ["0", "721", "abc"])
def test_invalid_window_is_rejected(test_environment, window):
    client, data = test_environment

    response = client.get(
        f"/risk/overview?window_hours={window}",
        headers=make_headers(data["analyst_id"]),
    )

    assert response.status_code == 422


def test_predictions_include_event_risk(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        add_prediction(
            db, data["company1_id"], data["company1_factory_id"],
            "suspicious", 0.9,
        )

    finally:
        db.close()

    response = client.get(
        "/predictions/", headers=make_headers(data["analyst_id"])
    )
    prediction = response.json()[0]

    assert prediction["threat_class"] == "suspicious"
    assert prediction["risk_score"] == pytest.approx(0.45)
    assert prediction["risk_level"] == "medium"
