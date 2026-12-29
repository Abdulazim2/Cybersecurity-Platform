"""Tests for the three trained anomaly models behind the ML adapter.

Most tests use small models trained here, so they run in CI. The last ones
use the ML team's real files and are skipped where those are not present.
"""

import json
import os
import warnings

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import (
    FunctionTransformer,
    OneHotEncoder,
    StandardScaler,
)
from sklearn.svm import OneClassSVM

from collector import iot_windows
from app.core import config
from app.ml import anomaly_explainer
from app.ml.adapters import indushield_adapter
from app.ml.adapters.indushield_adapter import MODELS, IndushieldAdapter
from app.ml.model_loader import load_model_file
from app.ml.traffic_features import Features
from app.models.notification import Notification
from app.models.prediction import Prediction
from app.services import ml_inference_service as ml
from app.services import live_ingestion_service
from app.services.data_ingestion_service import normalize_records
from app.services.explanation_service import normalize_explanation
from app.services.risk_service import classify_label
from test_rbac import (  # noqa: F401
    TestingSessionLocal,
    create_rbac_test_dataset,
    make_headers,
    test_environment,
)


ADAPTER = "app.ml.adapters.indushield_adapter:create_adapter"

FLOW = {
    "dst_port": 53, "proto": "udp", "service": "dns", "conn_state": "SF",
    "duration": 0.02, "src_bytes": 30, "dst_bytes": 60, "missed_bytes": 0,
    "src_pkts": 1, "src_ip_bytes": 58, "dst_pkts": 1, "dst_ip_bytes": 88,
}
WINDOW = {
    "packets": 20, "bytes": 900, "data_packets": 8, "syn": 1, "rst": 0,
    "udp": 0, "arp": 0, "icmp": 0, "http": 0, "http_bytes": 0, "modbus": 0,
    "unique_ip.dst_host": 2, "unique_tcp.srcport": 3, "unique_tcp.dstport": 3,
}
FLOOD = {**WINDOW, "packets": 5000, "syn": 5000, "unique_tcp.srcport": 4000}
EVENTS = [f"E{number}" for number in range(1, 30)]
BLOCK = {"E5": 3, "E22": 1, "E11": 3, "E9": 3, "E26": 3}
BAD_BLOCK = {"E5": 3, "E22": 1, "E7": 2, "E10": 1}
RATIOS = ("bytes", "data_packets", "syn", "rst", "udp", "arp", "icmp")
LOGON = {
    "hour": 10, "recent_fails": 0, "auth": "Kerberos", "result": "Success",
}


def scaled(numeric, categorical=()):
    return ColumnTransformer([
        ("num", StandardScaler(), list(numeric)),
        ("cat", OneHotEncoder(handle_unknown="ignore"), list(categorical)),
    ])


@pytest.fixture(scope="module")
def models_dir(tmp_path_factory):
    folder = tmp_path_factory.mktemp("models")
    rng = np.random.RandomState(0)
    rows = 200

    def save(name, pipe, frame, **extra):
        pipe.fit(frame)
        scores = -pipe.decision_function(frame)
        joblib.dump({
            "pipe": pipe,
            "suspicious": np.quantile(scores, 0.9),
            "attack": np.quantile(scores, 0.95),
            **extra,
        }, folder / name)

    flows = pd.DataFrame([FLOW] * rows)
    flows["duration"] = rng.uniform(0.01, 0.05, rows)
    flows["src_bytes"] = rng.randint(20, 60, rows)
    flows["dns_query"] = "-"
    save("traffic_model.joblib", Pipeline([
        ("features", Features()),
        ("scale", StandardScaler()),
        ("clip", FunctionTransformer(
            np.clip, kw_args={"a_min": -10, "a_max": 10}
        )),
        ("model", LocalOutlierFactor(n_neighbors=20, novelty=True)),
    ]), flows)

    windows = pd.DataFrame([WINDOW] * rows + [FLOOD] * rows, dtype=float)
    windows["bytes"] += rng.randint(0, 200, len(windows))

    for name in RATIOS:
        windows[f"{name}_per_packet"] = windows[name] / windows["packets"]

    forest = RandomForestClassifier(n_estimators=10, random_state=0)
    forest.fit(windows, [0] * rows + [1] * rows)
    joblib.dump({
        "model": forest,
        "features": list(windows.columns),
        "suspicious": np.float64(0.8),
        "window_seconds": 5,
    }, folder / "iot_window_model_v2.joblib")

    blocks = pd.DataFrame(
        [BLOCK] * rows + [BAD_BLOCK] * rows, columns=EVENTS
    ).fillna(0)
    joblib.dump(
        RandomForestClassifier(n_estimators=10, random_state=0).fit(
            blocks, [0] * rows + [1] * rows
        ),
        folder / "system_logs_rf.joblib",
    )

    logons = pd.DataFrame({
        "hour": rng.randint(8, 17, rows),
        "recent_fails": rng.randint(0, 2, rows),
        "auth": "Kerberos",
        "result": "Success",
    })
    save("auth_model.joblib", Pipeline([
        ("prep", scaled(["hour", "recent_fails"], ["auth", "result"])),
        ("model", OneClassSVM(nu=0.05)),
    ]), logons, num=["hour", "recent_fails"], cat=["auth", "result"])

    return folder


@pytest.fixture
def adapter(models_dir):
    return IndushieldAdapter(models_dir)


@pytest.fixture
def configured(models_dir, monkeypatch):
    monkeypatch.setattr(config, "ML_MODEL_ADAPTER", ADAPTER)
    monkeypatch.setattr(config, "ML_MODELS_DIR", models_dir)
    ml.reset_model_adapter()
    yield
    ml.reset_model_adapter()


# ------------------------------------------------------------- loading

def test_loader_refuses_files_that_run_code(tmp_path):
    marker = tmp_path / "ran"

    class Evil:
        def __reduce__(self):
            return os.mkdir, (str(marker),)

    path = tmp_path / "evil.joblib"
    joblib.dump(Evil(), path)

    with pytest.raises(Exception, match="not allowed"):
        load_model_file(path)

    assert not marker.exists()


def test_each_data_type_reports_its_state(adapter):
    states = {m["data_type"]: m["status"] for m in adapter.describe_models()}

    assert states == {
        "traffic_logs": "ready",
        "iot_logs": "ready",
        "authorization_logs": "ready",
        "system_logs": "ready",
    }


def test_a_broken_file_leaves_the_other_models_working(models_dir, tmp_path):
    (tmp_path / "iot_window_model_v2.joblib").write_bytes(b"not a model")
    (tmp_path / "traffic_model.joblib").write_bytes(
        (models_dir / "traffic_model.joblib").read_bytes()
    )
    adapter = IndushieldAdapter(tmp_path)
    states = {m["data_type"]: m["status"] for m in adapter.describe_models()}

    assert states["iot_logs"] == "error"
    assert states["authorization_logs"] == "not_configured"
    assert adapter.supports("traffic_logs")
    assert not adapter.supports("iot_logs")


def test_no_model_files_is_a_load_failure(tmp_path):
    with pytest.raises(RuntimeError):
        IndushieldAdapter(tmp_path)


# ---------------------------------------------------------- predictions

@pytest.mark.parametrize("data_type, usual, unusual", [
    ("traffic_logs", FLOW, {**FLOW, "dst_port": 4444, "src_bytes": 9e8}),
    ("iot_logs", WINDOW, FLOOD),
    (
        "authorization_logs", LOGON,
        {**LOGON, "hour": 3, "recent_fails": 60, "auth": "NTLM"},
    ),
])
def test_labels_follow_the_thresholds(adapter, data_type, usual, unusual):
    results = adapter.predict([usual, unusual], data_type=data_type)
    validated = ml.validate_inference_results(results, expected_count=2)

    assert validated[0].prediction_label == "normal"
    assert validated[1].prediction_label == "attack"

    output = validated[1].raw_output

    if data_type == "iot_logs":
        assert validated[1].confidence_score == output["attack_probability"]
        assert output["attack_probability"] > output["attack_threshold"]
        assert validated[0].confidence_score > 0.5
    else:
        assert validated[0].confidence_score is None
        assert output["anomaly_score"] > output["attack_threshold"]


def test_text_from_csv_scores_like_numbers(adapter):
    as_text = {key: str(value) for key, value in FLOW.items()}
    number, text = adapter.predict([FLOW, as_text], data_type="traffic_logs")

    assert number["raw_output"] == text["raw_output"]


def test_empty_window_is_refused(adapter):
    with pytest.raises(ml.MLRecordNotSupportedError, match="packets"):
        adapter.predict([{**WINDOW, "packets": 0}], data_type="iot_logs")


def test_packets_become_the_windows_the_model_reads(tmp_path, adapter):
    packets = tmp_path / "packets.csv"
    # Two packets in one 5-second window and one in the next.
    packets.write_text(
        "frame.time,ip.dst_host,tcp.srcport,tcp.dstport,tcp.flags,tcp.len,"
        "udp.port,arp.opcode,icmp.checksum,http.request.method,"
        "http.content_length,mbtcp.len\n"
        '"Dec 29, 2026 11:00:01.5",10.0.0.2,4001,502,0x0002,0,,,,,,\n'
        '"Dec 29, 2026 11:00:04.9",10.0.0.2,4001,502,0x0018,12,,,,,,6\n'
        '"Dec 29, 2026 11:00:05.0",10.0.0.3,,,,,53,,,,,\n',
        encoding="utf-8",
    )
    output = tmp_path / "windows.jsonl"
    iot_windows.main([
        str(packets), str(output), "--device-id", "gw", "--source-ip",
        "10.0.0.1", "--timestamp", "2026-12-29T11:00:00",
    ])
    first, second = map(json.loads, output.read_text().splitlines())

    assert {name: first[name] for name in (
        "packets", "bytes", "data_packets", "syn", "modbus",
        "unique_ip.dst_host", "unique_tcp.dstport",
    )} == {
        "packets": 2, "bytes": 12, "data_packets": 1, "syn": 1, "modbus": 1,
        "unique_ip.dst_host": 1, "unique_tcp.dstport": 1,
    }
    assert (second["packets"], second["udp"], second["syn"]) == (1, 1, 0)

    records = normalize_records([first, second], "iot_logs", list(first))
    assert len(adapter.predict(records, data_type="iot_logs")) == 2


def test_platform_names_are_accepted_for_traffic(adapter):
    renamed = {**FLOW, "protocol": "UDP", "destination_port": 53}
    del renamed["proto"], renamed["dst_port"]
    original, result = adapter.predict(
        [FLOW, renamed], data_type="traffic_logs"
    )

    assert original["raw_output"] == result["raw_output"]


@pytest.mark.parametrize("data_type, record, missing", [
    ("traffic_logs", {"dst_port": 80}, "conn_state"),
    ("iot_logs", {"temperature": 25.5}, "data_packets"),
    ("authorization_logs", {"username": "a"}, "recent_fails"),
    ("system_logs", {"level": "ERROR", "message": "disk"}, "E1 to E29"),
])
def test_missing_columns_are_refused_not_guessed(
    adapter, data_type, record, missing
):
    with pytest.raises(ml.MLRecordNotSupportedError, match=missing):
        adapter.predict([record], data_type=data_type)


def test_system_anomaly_is_a_warning_not_an_attack(adapter):
    normal, odd = adapter.predict([BLOCK, BAD_BLOCK], data_type="system_logs")

    assert normal["prediction_label"] == "normal"
    assert odd["prediction_label"] == "anomaly"
    assert classify_label(odd["prediction_label"]) == "suspicious"
    assert odd["confidence_score"] == odd["raw_output"]["anomaly_probability"]


@pytest.mark.parametrize("label", ["normal", "anomaly"])
def test_explanation_adds_up_to_the_result(adapter, label):
    record = BLOCK if label == "normal" else BAD_BLOCK
    result = adapter.predict([record], data_type="system_logs")[0]
    explanation = result["explanation"]

    assert result["prediction_label"] == label
    # SHAP values are for the label given, not always for "anomaly".
    assert explanation["base_value"] + sum(
        entry["contribution"] for entry in explanation["contributions"]
    ) == pytest.approx(result["confidence_score"])
    assert normalize_explanation(explanation, label)["contributions"]


@pytest.mark.parametrize("data_type, unusual, reason", [
    ("traffic_logs", {**FLOW, "src_bytes": 9e8}, "data_sent"),
    ("authorization_logs", {**LOGON, "recent_fails": 60}, "recent_fails"),
])
def test_anomaly_explanation_names_what_was_unusual(
    adapter, data_type, unusual, reason
):
    result = adapter.predict([unusual], data_type=data_type)[0]
    explanation = result["explanation"]
    strongest = max(
        explanation["contributions"], key=lambda entry: entry["contribution"]
    )
    score = result["raw_output"]["anomaly_score"]

    if data_type == "traffic_logs":
        score = np.log1p(score + 1)

    assert result["prediction_label"] != "normal"
    assert strongest["feature"] == reason
    assert explanation["base_value"] + sum(
        entry["contribution"] for entry in explanation["contributions"]
    ) == pytest.approx(score)
    assert normalize_explanation(explanation)["contributions"]


def test_failed_anomaly_explanation_keeps_the_prediction(adapter, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("no explanation")

    monkeypatch.setattr(anomaly_explainer, "_explain", fail)
    result = adapter.predict([FLOW], data_type="traffic_logs")[0]

    assert result["prediction_label"]
    assert result["explanation"] is None


def test_alerts_are_explained_first(adapter, monkeypatch):
    monkeypatch.setattr(indushield_adapter, "MAX_EXPLAINED", 2)
    results = adapter.predict(
        [BLOCK, BLOCK, BAD_BLOCK], data_type="system_logs"
    )

    assert [bool(result["explanation"]) for result in results] == [
        True, False, True
    ]
    # The right explanation stays with the right record.
    assert "E7" in {
        entry["feature"] for entry in results[2]["explanation"]["contributions"]
        if entry["value"] == 2
    }


def test_failed_explanation_keeps_the_prediction(adapter, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("no explanation")

    monkeypatch.setattr(indushield_adapter.shap, "TreeExplainer", fail)
    result = adapter.predict([BAD_BLOCK], data_type="system_logs")[0]

    assert result["prediction_label"] == "anomaly"
    assert result["explanation"] is None


@pytest.fixture
def traffic_only(models_dir, tmp_path):
    (tmp_path / "traffic_model.joblib").write_bytes(
        (models_dir / "traffic_model.joblib").read_bytes()
    )
    return tmp_path


@pytest.mark.parametrize("data_type", ["system_logs", None])
def test_uncovered_data_type_is_refused(traffic_only, data_type):
    adapter = IndushieldAdapter(traffic_only)

    with pytest.raises(ml.MLDataTypeNotSupportedError):
        adapter.predict([{}], data_type=data_type)


# ------------------------------------------------------------------ API

def make_dataset(data, data_type, record):
    db = TestingSessionLocal()
    try:
        dataset = create_rbac_test_dataset(
            db, data["factory_id"], data["admin_id"]
        )
        dataset.dataset_type = data_type
        dataset.records = [record]
        db.commit()
        return dataset.id
    finally:
        db.close()


def predict(client, data, dataset_id):
    return client.post(
        "/ml/predict",
        headers=make_headers(data["admin_id"]),
        json={"dataset_id": dataset_id, "record_index": 0},
    )


def test_api_saves_an_attack_and_notifies(test_environment, configured):
    client, data = test_environment
    dataset_id = make_dataset(
        data, "traffic_logs",
        {**FLOW, "dst_port": 4444, "src_bytes": 9e8},
    )
    response = predict(client, data, dataset_id)

    assert response.status_code == 200, response.text
    assert response.json()["result"]["prediction_label"] == "attack"

    db = TestingSessionLocal()
    try:
        saved = db.query(Prediction).filter(
            Prediction.uploaded_dataset_id == dataset_id
        ).one()
        assert saved.model_name == MODELS["traffic_logs"].name
        assert db.query(Notification).filter(
            Notification.prediction_id == saved.id,
            Notification.notification_type == "critical",
        ).count() == 1
    finally:
        db.close()


@pytest.mark.parametrize("data_type, record, status_code, text", [
    ("system_logs", {"message": "x"}, 422, "E1 to E29"),
    ("iot_logs", {"temperature": 1}, 422, "data_packets"),
])
def test_api_explains_and_saves_nothing(
    test_environment, configured, data_type, record, status_code, text
):
    client, data = test_environment
    dataset_id = make_dataset(data, data_type, record)
    response = predict(client, data, dataset_id)

    assert response.status_code == status_code
    assert text in response.json()["detail"]

    db = TestingSessionLocal()
    try:
        assert db.query(Prediction).filter(
            Prediction.uploaded_dataset_id == dataset_id
        ).count() == 0
    finally:
        db.close()


def test_api_reports_a_data_type_without_a_model(
    test_environment, configured, traffic_only, monkeypatch
):
    monkeypatch.setattr(config, "ML_MODELS_DIR", traffic_only)
    client, data = test_environment
    dataset_id = make_dataset(data, "system_logs", BLOCK)
    response = predict(client, data, dataset_id)

    assert response.status_code == 503
    assert "this data type" in response.json()["detail"]


def test_status_lists_every_model(test_environment, configured):
    client, data = test_environment
    body = client.get(
        "/ml/status", headers=make_headers(data["admin_id"])
    ).json()

    assert body["status"] == "ready"
    assert body["message"].startswith("4 of 4")
    assert len(body["models"]) == 4


def test_live_data_is_queued_only_for_covered_types(
    configured, traffic_only, monkeypatch
):
    monkeypatch.setattr(config, "ML_MODELS_DIR", traffic_only)
    assert live_ingestion_service.model_is_configured("traffic_logs")
    assert not live_ingestion_service.model_is_configured("system_logs")


# ---------------------------------------------------- real trained files

REAL_FILES = all(
    any((config.ML_MODELS_DIR / name).is_file() for name in spec.filenames)
    for spec in MODELS.values()
)


REAL_SCORES = [
    ("traffic_logs", {
        **FLOW, "dst_port": 443, "proto": "tcp", "service": "ssl",
        "duration": 1.2, "src_bytes": 900, "dst_bytes": 5200,
        "src_pkts": 12, "src_ip_bytes": 1500, "dst_pkts": 14,
        "dst_ip_bytes": 5900,
    }, "anomaly_score", -0.5067268103014007),
    ("iot_logs", WINDOW, "attack_probability", 0.9998812051934323),
    ("system_logs", {"E5": 3, "E22": 1}, "anomaly_probability", 0.83),
    ("authorization_logs", {
        "hour": 10, "failed": 0, "new_dst": 0, "new_src": 0,
        "recent_fails": 0, "log_gap": 0.7, "duser_diff": 0,
        "user_events_1h": 300, "user_fail_rate_1h": 0, "user_dst_1h": 5,
        "auth": "Kerberos", "logon": "Network", "orient": "LogOn",
        "result": "Success",
    }, "anomaly_score", -72.27915716796366),
]


@pytest.mark.skipif(not REAL_FILES, reason="trained model files not present")
def test_real_models_keep_their_training_scores():
    """Scores computed with the training version, scikit-learn 1.6.1."""

    with warnings.catch_warnings():
        # The files were saved by 1.6.1; this test is the check for that.
        warnings.simplefilter("ignore")
        adapter = IndushieldAdapter()

    for data_type, record, score, expected in REAL_SCORES:
        result = adapter.predict([record], data_type=data_type)[0]
        assert result["raw_output"][score] == pytest.approx(
            expected, rel=1e-6
        )

