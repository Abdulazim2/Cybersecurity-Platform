"""Tests for the pluggable ML model adapter layer."""

import sys
import types

import pytest

from app.core import config
from app.models.prediction import Prediction
from app.services import ml_inference_service as ml
from test_rbac import (  # noqa: F401
    TestingSessionLocal,
    create_rbac_test_dataset,
    make_headers,
    test_environment,
)


FAKE_MODULE = "app.ml.adapters.fake_test_adapter"


class FakeAdapter:
    model_name = "Fake IDS"
    model_version = "1.2.3"

    def __init__(self, label="attack"):
        self.label = label
        self.calls = []

    def predict(self, records):
        self.calls.append(records)
        return [
            {"prediction_label": self.label, "confidence_score": 0.9}
            for _ in records
        ]


@pytest.fixture(autouse=True)
def _isolated_adapter(monkeypatch):
    ml.reset_model_adapter()
    monkeypatch.setattr(config, "ML_MODEL_ADAPTER", None)
    yield
    ml.reset_model_adapter()


def install_fake_module(monkeypatch, factory):
    module = types.ModuleType(FAKE_MODULE)
    module.create_adapter = factory
    monkeypatch.setitem(sys.modules, FAKE_MODULE, module)
    monkeypatch.setattr(
        config, "ML_MODEL_ADAPTER", f"{FAKE_MODULE}:create_adapter"
    )


# ------------------------------------------------------------------
# Setting validation
# ------------------------------------------------------------------

@pytest.mark.parametrize("value", [
    "os:system",                                  # outside the package
    "app.ml.adapters.x",                          # no factory
    "app.ml.adapters.x:",                         # empty factory
    "app.ml.adapters.x:not valid",                # bad identifier
    "app.ml.adapters..x:f",                       # bad module path
    "app.ml.adaptersevil.x:f",                    # prefix trick
])
def test_invalid_adapter_setting_is_rejected(monkeypatch, value):
    monkeypatch.setenv("ML_MODEL_ADAPTER", value)

    with pytest.raises(RuntimeError):
        config._read_ml_model_adapter()


def test_valid_adapter_setting_is_accepted(monkeypatch):
    value = "app.ml.adapters.indushield_adapter:create_adapter"
    monkeypatch.setenv("ML_MODEL_ADAPTER", f"  {value} ")

    assert config._read_ml_model_adapter() == value


def test_empty_adapter_setting_means_not_configured(monkeypatch):
    monkeypatch.setenv("ML_MODEL_ADAPTER", "")

    assert config._read_ml_model_adapter() is None


# ------------------------------------------------------------------
# Loading and status
# ------------------------------------------------------------------

def test_status_not_configured_by_default():
    status = ml.get_ml_pipeline_status()

    assert status["status"] == "not_configured"
    assert status["model_loaded"] is False


def test_status_ready_with_adapter(monkeypatch):
    install_fake_module(monkeypatch, FakeAdapter)

    status = ml.get_ml_pipeline_status()

    assert status == {
        "status": "ready",
        "model_loaded": True,
        "message": "The ML model is loaded and ready.",
        "model_name": "Fake IDS",
        "model_version": "1.2.3",
    }


def test_adapter_is_loaded_only_once(monkeypatch):
    created = []

    def factory():
        created.append(1)
        return FakeAdapter()

    install_fake_module(monkeypatch, factory)

    ml.get_model_adapter()
    ml.get_model_adapter()
    ml.run_inference([{"a": 1}])

    assert len(created) == 1


def test_load_failure_is_reported_and_cached(monkeypatch):
    created = []

    def broken_factory():
        created.append(1)
        raise FileNotFoundError("C:/secret/path/model.onnx")

    install_fake_module(monkeypatch, broken_factory)

    status = ml.get_ml_pipeline_status()

    assert status["status"] == "error"
    assert status["model_loaded"] is False
    # Internal details (paths, messages) never reach the API.
    assert "secret" not in str(status)

    with pytest.raises(ml.MLModelUnavailableError):
        ml.run_inference([{"a": 1}])

    assert len(created) == 1


@pytest.mark.parametrize("bad_adapter", [
    object(),                                        # no predict
    types.SimpleNamespace(model_name="", model_version=None,
                          predict=lambda records: []),
    types.SimpleNamespace(model_name=None, model_version=None,
                          predict=lambda records: []),
])
def test_adapter_without_contract_is_rejected(monkeypatch, bad_adapter):
    install_fake_module(monkeypatch, lambda: bad_adapter)

    assert ml.get_ml_pipeline_status()["status"] == "error"


def test_missing_adapter_module_is_reported_as_error(monkeypatch):
    monkeypatch.setattr(
        config,
        "ML_MODEL_ADAPTER",
        "app.ml.adapters.does_not_exist:create_adapter"
    )

    assert ml.get_ml_pipeline_status()["status"] == "error"


def test_example_template_never_predicts(monkeypatch):
    monkeypatch.setattr(
        config,
        "ML_MODEL_ADAPTER",
        "app.ml.adapters.example_adapter:create_adapter"
    )

    assert ml.get_ml_pipeline_status()["status"] == "ready"

    with pytest.raises(NotImplementedError):
        ml.run_inference([{"a": 1}])


# ------------------------------------------------------------------
# Inference
# ------------------------------------------------------------------

def test_run_inference_fills_model_identity(monkeypatch):
    install_fake_module(monkeypatch, FakeAdapter)

    results = ml.run_inference([{"a": 1}, {"a": 2}])

    assert len(results) == 2
    assert results[0]["model_name"] == "Fake IDS"
    assert results[0]["model_version"] == "1.2.3"
    assert ml.validate_inference_results(results, expected_count=2)


def test_run_inference_keeps_model_identity_from_result(monkeypatch):
    class Adapter(FakeAdapter):
        def predict(self, records):
            return [{
                "model_name": "Sub Model",
                "model_version": "9",
                "prediction_label": "normal",
            }]

    install_fake_module(monkeypatch, Adapter)

    result = ml.run_inference([{"a": 1}])[0]

    assert result["model_name"] == "Sub Model"
    assert result["model_version"] == "9"


def test_run_inference_without_model_raises_not_configured():
    with pytest.raises(ml.MLModelNotConfiguredError):
        ml.run_inference([{"a": 1}])


# ------------------------------------------------------------------
# API end to end
# ------------------------------------------------------------------

def _dataset_id(data):
    db = TestingSessionLocal()

    try:
        return create_rbac_test_dataset(
            db,
            data["company1_id"],
            data["company1_factory_id"],
            data["admin_id"]
        ).id

    finally:
        db.close()


def test_api_status_reports_ready_model(test_environment, monkeypatch):
    client, data = test_environment
    install_fake_module(monkeypatch, FakeAdapter)

    response = client.get(
        "/ml/status", headers=make_headers(data["analyst_id"])
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert response.json()["model_name"] == "Fake IDS"


def test_api_predict_uses_adapter_and_saves(test_environment, monkeypatch):
    client, data = test_environment
    adapter = FakeAdapter(label="attack")
    install_fake_module(monkeypatch, lambda: adapter)
    dataset_id = _dataset_id(data)

    response = client.post(
        "/ml/predict",
        headers=make_headers(data["analyst_id"]),
        json={"dataset_id": dataset_id, "record_index": 1}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["result"]["model_name"] == "Fake IDS"
    assert body["result"]["prediction_label"] == "attack"
    assert adapter.calls == [[{"timestamp": "2026-11-05", "event": "logout"}]]

    db = TestingSessionLocal()

    try:
        saved = db.get(Prediction, body["prediction_id"])
        assert saved.model_name == "Fake IDS"
        assert saved.model_version == "1.2.3"
        assert saved.company_id == data["company1_id"]

    finally:
        db.close()


def test_api_predict_returns_503_when_model_broken(
    test_environment, monkeypatch
):
    client, data = test_environment

    def broken():
        raise RuntimeError("boom")

    install_fake_module(monkeypatch, broken)
    dataset_id = _dataset_id(data)

    response = client.post(
        "/ml/predict",
        headers=make_headers(data["admin_id"]),
        json={"dataset_id": dataset_id, "record_index": 0}
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "ML model is unavailable"


def test_api_predict_rejects_invalid_adapter_output(
    test_environment, monkeypatch
):
    client, data = test_environment

    class Adapter(FakeAdapter):
        def predict(self, records):
            return [{"prediction_label": "", "unexpected": "x"}]

    install_fake_module(monkeypatch, Adapter)
    dataset_id = _dataset_id(data)

    response = client.post(
        "/ml/predict",
        headers=make_headers(data["admin_id"]),
        json={"dataset_id": dataset_id, "record_index": 0}
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "ML inference returned an invalid result"
    )
