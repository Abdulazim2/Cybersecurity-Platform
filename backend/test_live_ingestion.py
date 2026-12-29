"""Tests for live factory connections: batches, security and analysis."""

import json

import pytest

from app.api import live_ingestion
from app.core import config
from app.models.alert import SecurityAlert
from app.models.factory_sensor import FactorySensor
from app.models.prediction import Prediction
from app.models.uploaded_dataset import UploadedDataset
from app.services import live_ingestion_service
from app.services.live_ingestion_service import MAX_BATCH_RECORDS
from test_rbac import (  # noqa: F401
    TestingSessionLocal,
    make_headers,
    test_environment,
)


def flow(index=0, packets=12, source="10.0.0.5"):
    return {
        "timestamp": f"2026-12-10T10:00:{index % 60:02d}",
        "source_ip": source,
        "destination_ip": "10.0.0.20",
        "protocol": "tcp",
        "packet_count": packets,
    }


def connect(client, data, data_type="traffic_logs", name="Edge collector"):
    response = client.post(
        "/sensors/",
        json={
            "name": name,
            "factory_id": data["factory_id"],
            "data_type": data_type,
        },
        headers=make_headers(data["admin_id"]),
    )
    assert response.status_code == 201, response.text
    return response.json()


def send(client, token, records=None, body=None):
    return client.post(
        "/sensors/batches",
        content=json.dumps(body if body is not None else {"records": records}),
        headers={"X-Sensor-Token": token, "Content-Type": "application/json"},
    )


def live_datasets():
    db = TestingSessionLocal()
    try:
        return db.query(UploadedDataset).filter(
            UploadedDataset.source == "live"
        ).order_by(UploadedDataset.id).all()
    finally:
        db.close()


# ---------------------------------------------------------- connections


def test_connection_has_type_prefix_and_hint(test_environment):
    client, data = test_environment

    created = connect(client, data, data_type="iot_logs")

    assert created["sensor_token"].startswith("isk_")
    assert created["token_hint"] == created["sensor_token"][-4:]
    assert created["data_type"] == "iot_logs"

    listed = client.get(
        "/sensors/", headers=make_headers(data["admin_id"])
    ).json()
    entry = next(item for item in listed if item["id"] == created["id"])

    assert entry["data_type"] == "iot_logs"
    assert entry["token_hint"] == created["token_hint"]
    assert entry["records_received"] == 0
    assert "sensor_token" not in entry


def test_unknown_data_type_is_rejected(test_environment):
    client, data = test_environment

    response = client.post(
        "/sensors/",
        json={"name": "x collector", "factory_id": data["factory_id"],
              "data_type": "video"},
        headers=make_headers(data["admin_id"]),
    )

    assert response.status_code == 422


# ---------------------------------------------------------- batches


def test_batch_is_stored_as_live_dataset(test_environment, monkeypatch):
    monkeypatch.setattr(config, "PSEUDONYMIZATION_KEY", None)
    client, data = test_environment
    token = connect(client, data)["sensor_token"]

    first = send(client, token, [flow(0), flow(1)])
    second = send(client, token, [flow(2)])

    assert first.status_code == 201, first.text
    assert first.json()["accepted"] == 2
    assert first.json()["analysis"] == "model_not_configured"
    # Batches of the same hour go to the same dataset.
    assert second.json()["dataset_id"] == first.json()["dataset_id"]

    [dataset] = live_datasets()
    assert dataset.records_count == 3
    assert dataset.uploaded_by is None
    assert dataset.factory_id == data["factory_id"]
    assert dataset.dataset_type == "traffic_logs"
    assert dataset.filename.startswith("live-Edge-collector-")
    assert dataset.records[0]["protocol"] == "TCP"  # normalized like uploads

    db = TestingSessionLocal()
    try:
        sensor = db.query(FactorySensor).one()
        assert sensor.records_received == 3
        assert sensor.last_seen is not None
    finally:
        db.close()

    # Live datasets show in the dataset list like uploads.
    listed = client.get(
        "/data-upload/", headers=make_headers(data["analyst_id"])
    ).json()
    assert listed[0]["dataset_id"] == dataset.id


def test_live_identifiers_are_pseudonymized(test_environment, monkeypatch):
    monkeypatch.setattr(config, "PSEUDONYMIZATION_KEY", b"k" * 40)
    client, data = test_environment
    token = connect(client, data)["sensor_token"]

    assert send(client, token, [flow()]).status_code == 201

    [dataset] = live_datasets()
    assert dataset.pseudonymized is True
    assert dataset.records[0]["source_ip"].startswith("ip-")
    assert "10.0.0.5" not in json.dumps(dataset.records)


@pytest.mark.parametrize("headers", [{}, {"X-Sensor-Token": "isk_wrong"}])
def test_batches_need_a_valid_token(test_environment, headers):
    client, _ = test_environment

    response = client.post(
        "/sensors/batches", json={"records": [flow()]}, headers=headers
    )

    assert response.status_code == 401
    assert live_datasets() == []


def test_disabled_connection_is_refused(test_environment):
    client, data = test_environment
    created = connect(client, data)

    client.patch(
        f"/sensors/{created['id']}/status", json={"is_active": False},
        headers=make_headers(data["admin_id"]),
    )

    assert send(client, created["sensor_token"], [flow()]).status_code == 401


@pytest.mark.parametrize(
    "body, code",
    [
        ({"records": []}, 422),
        ({"records": [flow()], "factory_id": 99}, 422),  # no extra fields
        ({"records": [{"timestamp": "2026-12-10T10:00:00"}]}, 422),
        ({"records": [{**flow(), "nested": {"a": 1}}]}, 422),
        ({"records": [{**flow(), "source_ip": "not-an-ip"}]}, 422),
        ({"records": [flow(i) for i in range(MAX_BATCH_RECORDS + 1)]}, 422),
        ({"records": "x"}, 422),
    ],
)
def test_invalid_batches_are_rejected(test_environment, body, code):
    client, data = test_environment
    token = connect(client, data)["sensor_token"]

    assert send(client, token, body=body).status_code == code
    assert live_datasets() == []


def test_bad_json_and_oversized_bodies(test_environment):
    client, data = test_environment
    token = connect(client, data)["sensor_token"]
    headers = {"X-Sensor-Token": token, "Content-Type": "application/json"}

    bad = client.post("/sensors/batches", content=b"{nope", headers=headers)
    assert bad.status_code == 400

    huge = client.post(
        "/sensors/batches",
        content=json.dumps({"records": [{**flow(), "note": "x" * 3000}] * 400}),
        headers=headers,
    )
    assert huge.status_code == 413


def test_batches_are_rate_limited(test_environment, monkeypatch):
    client, data = test_environment
    token = connect(client, data)["sensor_token"]
    monkeypatch.setattr(live_ingestion_service.batch_limiter, "limit", 2)

    assert send(client, token, [flow()]).status_code == 201
    assert send(client, token, [flow()]).status_code == 201

    limited = send(client, token, [flow()])

    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1


def test_rotating_the_token(test_environment):
    client, data = test_environment
    created = connect(client, data)

    rotated = client.post(
        f"/sensors/{created['id']}/rotate-token",
        headers=make_headers(data["admin_id"]),
    )

    assert rotated.status_code == 200
    new_token = rotated.json()["sensor_token"]
    assert new_token != created["sensor_token"]
    assert send(client, created["sensor_token"], [flow()]).status_code == 401
    assert send(client, new_token, [flow()]).status_code == 201


def test_rotation_is_admin_only(test_environment):
    client, data = test_environment
    created = connect(client, data)
    path = f"/sensors/{created['id']}/rotate-token"

    analyst = client.post(path, headers=make_headers(data["analyst_id"]))

    assert analyst.status_code == 403

    assert client.post(
        path, headers=make_headers(data["super_admin_id"])
    ).status_code == 200


# ---------------------------------------------------------- analysis


def test_new_records_are_analysed(test_environment, monkeypatch):
    client, data = test_environment
    token = connect(client, data)["sensor_token"]

    def fake_model(records, data_type=None):
        return [
            {
                "prediction_label": "attack" if r["packet_count"] > 100 else "normal",
                "confidence_score": 0.9,
                "model_name": "Traffic model",
            }
            for r in records
        ]

    monkeypatch.setattr(live_ingestion, "model_is_configured", lambda data_type: True)
    monkeypatch.setattr(live_ingestion_service, "run_inference", fake_model)

    send(client, token, [flow(0), flow(1)])
    response = send(client, token, [flow(2), flow(3, packets=5000)])

    assert response.json()["analysis"] == "queued"

    db = TestingSessionLocal()
    try:
        predictions = db.query(Prediction).order_by(Prediction.record_index).all()
        alerts = db.query(SecurityAlert).all()
    finally:
        db.close()

    # Each record analysed once, at its place in the live dataset.
    assert [p.record_index for p in predictions] == [0, 1, 2, 3]
    assert [p.prediction_label for p in predictions][-1] == "attack"
    assert len(alerts) == 1 and alerts[0].severity == "critical"


def test_live_traffic_appears_in_network_monitoring(test_environment):
    client, data = test_environment
    token = connect(client, data)["sensor_token"]
    zeek = {
        **flow(1), "dst_port": 502, "src_bytes": 9e12, "dst_bytes": 5,
        "protocol": "tcp",
    }
    zeek.pop("destination_port", None)
    zeek.pop("bytes_transferred", None)
    send(client, token, [flow(0), zeek])

    events = client.get(
        "/network-events/", headers=make_headers(data["admin_id"])
    ).json()

    assert len(events) == 2
    event = next(e for e in events if e["destination_port"] == 502)
    assert event["protocol"] == "TCP"
    # Larger than the column can hold: capped instead of losing the batch.
    assert event["bytes_transferred"] == 2_147_483_647


def test_only_traffic_makes_network_events(test_environment):
    client, data = test_environment
    token = connect(client, data, data_type="system_logs")["sensor_token"]
    record = {
        "timestamp": "2026-12-29T10:00:00", "source": "nn", "level": "INFO",
        "message": "block",
    }

    assert send(client, token, [record]).status_code == 201
    assert client.get(
        "/network-events/", headers=make_headers(data["admin_id"])
    ).json() == []


def test_model_failure_keeps_the_data(test_environment, monkeypatch):
    client, data = test_environment
    token = connect(client, data)["sensor_token"]

    def broken(records, data_type=None):
        raise RuntimeError("model crashed")

    monkeypatch.setattr(live_ingestion, "model_is_configured", lambda data_type: True)
    monkeypatch.setattr(live_ingestion_service, "run_inference", broken)

    assert send(client, token, [flow()]).status_code == 201
    assert live_datasets()[0].records_count == 1


# ---------------------------------------------------------- collector file


def test_collector_download_is_admin_only(test_environment):
    client, data = test_environment

    admin = client.get(
        "/sensors/collector/download", headers=make_headers(data["admin_id"])
    )
    analyst = client.get(
        "/sensors/collector/download", headers=make_headers(data["analyst_id"])
    )

    assert admin.status_code == 200
    assert "INDUSHIELD collector" in admin.text
    assert analyst.status_code == 403


def test_data_types_list_required_columns(test_environment):
    client, data = test_environment

    types = client.get(
        "/sensors/data-types", headers=make_headers(data["admin_id"])
    ).json()
    traffic = next(item for item in types if item["data_type"] == "traffic_logs")

    assert {item["data_type"] for item in types} == {
        "traffic_logs", "iot_logs", "system_logs", "authorization_logs"
    }
    assert "source_ip" in traffic["required"]
