"""Tests for alert triage: creation with predictions, the status workflow,
the audit trail, company scoping, analyst feedback and risk."""

import pytest

from app.models.alert import AlertEvent, SecurityAlert
from app.models.uploaded_dataset import UploadedDataset
from app.schemas.prediction import PredictionCreate
from app.services.alert_service import MAX_NOTE_LENGTH
from app.services.prediction_service import save_prediction_and_notification
from test_rbac import (  # noqa: F401
    TestingSessionLocal,
    make_headers,
    test_environment,
)


def flag(data, label="attack", confidence=0.9, company="company1"):
    """Save a prediction through the real pipeline; return its alert id."""

    db = TestingSessionLocal()

    try:
        dataset = UploadedDataset(
            company_id=data[f"{company}_id"],
            factory_id=data[f"{company}_factory_id"],
            uploaded_by=(
                data["admin_id"] if company == "company1"
                else data["foreign_user_id"]
            ),
            dataset_type="traffic_logs",
            filename="flows.csv",
            records_count=1,
            columns=["Trate"],
            records=[{"Trate": 4200}],
        )
        db.add(dataset)
        db.commit()
        db.refresh(dataset)

        prediction = save_prediction_and_notification(
            db,
            dataset,
            PredictionCreate(
                uploaded_dataset_id=dataset.id,
                record_index=0,
                model_name="Traffic model",
                prediction_label=label,
                confidence_score=confidence,
            ),
        )

        alert = (
            db.query(SecurityAlert)
            .filter(SecurityAlert.prediction_id == prediction.id)
            .one_or_none()
        )

        return alert.id if alert else None

    finally:
        db.close()


def patch(client, user_id, alert_id, status, note=None):
    return client.patch(
        f"/alerts/{alert_id}",
        json={"status": status, "note": note},
        headers=make_headers(user_id),
    )


def factory_risk(client, data):
    overview = client.get(
        "/risk/overview", headers=make_headers(data["analyst_id"])
    ).json()

    return next(
        item["score"] for item in overview["factories"]
        if item["factory_id"] == data["company1_factory_id"]
    )


def test_alerts_require_authentication(test_environment):
    client, _ = test_environment

    assert client.get("/alerts/").status_code == 401


def test_flagged_predictions_open_alerts(test_environment):
    client, data = test_environment

    attack_id = flag(data, "attack")
    suspicious_id = flag(data, "anomaly")

    assert flag(data, "normal") is None

    db = TestingSessionLocal()

    try:
        severities = {
            alert.id: (alert.severity, alert.status)
            for alert in db.query(SecurityAlert).all()
        }
        events = db.query(AlertEvent).count()

    finally:
        db.close()

    assert severities == {
        attack_id: ("critical", "open"),
        suspicious_id: ("warning", "open"),
    }
    # The creation is the first entry of each audit trail.
    assert events == 2


def test_list_filters_and_counts(test_environment):
    client, data = test_environment
    headers = make_headers(data["analyst_id"])

    attack_id = flag(data, "attack")
    flag(data, "suspicious")
    flag(data, "attack", company="company2")

    response = client.get("/alerts/", headers=headers)

    assert response.status_code == 200
    assert response.headers["X-Total-Count"] == "2"
    first = response.json()[0]
    assert first["factory_name"]
    assert first["model_name"] == "Traffic model"

    critical = client.get("/alerts/?severity=critical", headers=headers)
    assert [item["id"] for item in critical.json()] == [attack_id]

    patch(client, data["analyst_id"], attack_id, "acknowledged")

    acknowledged = client.get("/alerts/?status=acknowledged", headers=headers)
    assert [item["id"] for item in acknowledged.json()] == [attack_id]

    counts = client.get("/alerts/counts", headers=headers).json()
    assert counts == {
        "open": 1, "acknowledged": 1, "resolved": 0, "false_positive": 0
    }

    bad = client.get("/alerts/?status=closed", headers=headers)
    assert bad.status_code == 422


def test_triage_workflow_and_audit_trail(test_environment):
    client, data = test_environment
    alert_id = flag(data, "attack", 0.95)

    acknowledged = patch(client, data["analyst_id"], alert_id, "acknowledged")
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "acknowledged"

    # Resolving needs a note.
    assert patch(
        client, data["analyst_id"], alert_id, "resolved"
    ).status_code == 422
    assert patch(
        client, data["analyst_id"], alert_id, "resolved", "   "
    ).status_code == 422

    resolved = patch(
        client, data["admin_id"], alert_id, "resolved",
        "Blocked host 10.0.0.9 at the firewall",
    )
    assert resolved.status_code == 200
    assert resolved.json()["status_note"] == (
        "Blocked host 10.0.0.9 at the firewall"
    )

    # Closed alerts can only be reopened.
    assert patch(
        client, data["analyst_id"], alert_id, "acknowledged"
    ).status_code == 409

    reopened = patch(
        client, data["analyst_id"], alert_id, "open", "Host seen again"
    )
    assert reopened.status_code == 200

    detail = client.get(
        f"/alerts/{alert_id}", headers=make_headers(data["analyst_id"])
    ).json()

    assert detail["prediction"]["prediction_label"] == "attack"
    assert detail["risk_level"] == "critical"
    assert [
        (event["from_status"], event["to_status"], event["username"])
        for event in detail["events"]
    ] == [
        (None, "open", None),
        ("open", "acknowledged", "test_analyst"),
        ("acknowledged", "resolved", "test_admin"),
        ("resolved", "open", "test_analyst"),
    ]


def test_cannot_move_to_same_status(test_environment):
    client, data = test_environment
    alert_id = flag(data)

    response = patch(client, data["analyst_id"], alert_id, "open", "again")

    assert response.status_code == 409


def test_note_length_is_limited(test_environment):
    client, data = test_environment
    alert_id = flag(data)

    response = patch(
        client, data["analyst_id"], alert_id, "false_positive",
        "x" * (MAX_NOTE_LENGTH + 1),
    )

    assert response.status_code == 422


def test_other_company_alerts_are_hidden(test_environment):
    client, data = test_environment
    foreign_id = flag(data, company="company2")

    assert client.get(
        f"/alerts/{foreign_id}", headers=make_headers(data["analyst_id"])
    ).status_code == 404
    assert patch(
        client, data["admin_id"], foreign_id, "acknowledged"
    ).status_code == 404

    # Super Admin sees every company.
    assert client.get(
        f"/alerts/{foreign_id}", headers=make_headers(data["super_admin_id"])
    ).status_code == 200


def test_false_positive_removes_risk(test_environment):
    client, data = test_environment
    alert_id = flag(data, "attack", 0.9)

    assert factory_risk(client, data) == pytest.approx(0.9, abs=1e-3)

    patch(
        client, data["analyst_id"], alert_id, "false_positive",
        "Scheduled PLC firmware backup",
    )
    assert factory_risk(client, data) == 0.0

    patch(client, data["analyst_id"], alert_id, "open", "Not the backup")
    assert factory_risk(client, data) == pytest.approx(0.9, abs=1e-3)


def test_feedback_lists_analyst_verdicts(test_environment):
    client, data = test_environment
    real_id = flag(data, "attack", 0.97)
    noise_id = flag(data, "suspicious", 0.6)
    flag(data, "attack")  # still open: not feedback yet

    patch(client, data["analyst_id"], real_id, "resolved", "Confirmed DoS")
    patch(
        client, data["analyst_id"], noise_id, "false_positive",
        "Maintenance window",
    )

    response = client.get(
        "/alerts/feedback", headers=make_headers(data["analyst_id"])
    )

    assert response.status_code == 200
    verdicts = {item["alert_id"]: item for item in response.json()}

    assert set(verdicts) == {real_id, noise_id}
    assert verdicts[real_id]["verdict"] == "true_positive"
    assert verdicts[noise_id]["verdict"] == "false_positive"
    assert verdicts[noise_id]["note"] == "Maintenance window"
    assert verdicts[noise_id]["confidence_score"] == 0.6
    assert verdicts[real_id]["record_index"] == 0
