"""Tests for normalizing model explanations for the dashboard."""

import math

import pytest

from app.models.prediction import Prediction
from app.models.uploaded_dataset import UploadedDataset
from app.services.explanation_service import (
    MAX_CONTRIBUTIONS,
    normalize_explanation,
)
from test_rbac import (  # noqa: F401
    TestingSessionLocal,
    make_headers,
    test_environment,
)


def features(result):
    return [entry["feature"] for entry in result["contributions"]]


def test_recommended_shape():
    result = normalize_explanation(
        {
            "method": "SHAP",
            "base_value": 0.07,
            "contributions": [
                {"feature": "Proto", "value": "tcp", "contribution": -0.05},
                {"feature": "Trate", "value": 4200, "contribution": 0.31},
                {"feature": "Dport", "value": 502, "contribution": 0.22},
            ],
        },
        label="attack",
    )

    assert result["method"] == "shap"
    assert result["base_value"] == 0.07
    # Strongest influence first, whatever its sign.
    assert features(result) == ["Trate", "Dport", "Proto"]
    assert result["contributions"][0]["value"] == 4200
    assert result["omitted"] == 0
    assert result["summary"] == (
        "Main reasons for 'attack': Trate = 4200 (+0.31), "
        "Dport = 502 (+0.22)."
    )


def test_shap_library_arrays():
    result = normalize_explanation(
        {
            "feature_names": ["Dur", "Trate"],
            "shap_values": [0.09, 0.31],
            "feature_values": [2, 4200],
            "base_value": 0.1,
        }
    )

    assert features(result) == ["Trate", "Dur"]
    assert result["contributions"][1]["value"] == 2
    assert result["summary"].startswith("Main reasons for this result:")


def test_flat_mapping():
    result = normalize_explanation({"Trate": 0.31, "Proto": -0.05})

    assert features(result) == ["Trate", "Proto"]
    assert result["contributions"][0]["value"] is None
    assert result["base_value"] is None


def test_model_summary_is_kept():
    result = normalize_explanation(
        {"Trate": 0.31, "summary": "  Write to setpoint from unknown host. "}
    )

    # A text value makes this not a flat mapping: unrecognized.
    assert result is None

    result = normalize_explanation(
        {
            "contributions": [{"feature": "Trate", "contribution": 0.3}],
            "summary": "  Write to setpoint from unknown host. ",
        }
    )

    assert result["summary"] == "Write to setpoint from unknown host."


def test_only_negative_contributions():
    result = normalize_explanation({"Proto": -0.05})

    assert result["summary"] == (
        "No feature pushed the model toward this result."
    )


def test_long_explanations_are_capped():
    raw = {f"f{i}": i / 100 for i in range(1, 31)}

    result = normalize_explanation(raw)

    assert len(result["contributions"]) == MAX_CONTRIBUTIONS
    assert result["omitted"] == 30 - MAX_CONTRIBUTIONS
    assert result["contributions"][0]["feature"] == "f30"


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "Trate is high",
        [0.31, 0.22],
        {},
        {"status": "attack"},
        {"Trate": True},
        {"feature_names": ["a", "b"], "shap_values": [0.1]},
        {"contributions": [{"feature": "", "contribution": 0.2}]},
        {"contributions": [{"feature": "x", "contribution": "0.2"}]},
        {"contributions": [{"feature": "x" * 101, "contribution": 0.2}]},
    ],
)
def test_unrecognized_shapes_return_none(raw):
    assert normalize_explanation(raw) is None


def test_invalid_entries_are_dropped():
    result = normalize_explanation(
        {
            "contributions": [
                {"feature": "good", "contribution": 0.2},
                {"feature": "nan", "contribution": math.nan},
                {"feature": "bool", "contribution": False},
                "not an entry",
            ],
            "base_value": math.inf,
        }
    )

    assert features(result) == ["good"]
    assert result["base_value"] is None


def test_predictions_api_returns_explanation(test_environment):
    client, data = test_environment
    db = TestingSessionLocal()

    try:
        dataset = UploadedDataset(
            company_id=data["company1_id"],
            factory_id=data["company1_factory_id"],
            uploaded_by=data["admin_id"],
            dataset_type="traffic_logs",
            filename="flows.csv",
            records_count=1,
            columns=["Trate"],
            records=[{"Trate": 4200}],
        )
        db.add(dataset)
        db.flush()

        for raw in ({"Trate": 0.31, "Dport": 0.22}, {"status": "x"}):
            db.add(
                Prediction(
                    company_id=data["company1_id"],
                    factory_id=data["company1_factory_id"],
                    uploaded_dataset_id=dataset.id,
                    model_name="Traffic model",
                    prediction_label="attack",
                    confidence_score=0.93,
                    shap_explanation=raw,
                )
            )

        db.commit()

    finally:
        db.close()

    response = client.get(
        "/predictions/", headers=make_headers(data["analyst_id"])
    )
    by_raw = {
        tuple(item["shap_explanation"]): item for item in response.json()
    }

    explained = by_raw[("Trate", "Dport")]
    assert explained["explanation"]["contributions"][0]["feature"] == "Trate"
    assert explained["shap_explanation"] == {"Trate": 0.31, "Dport": 0.22}

    # Unrecognized: no normalized view, raw form still returned.
    assert by_raw[("status",)]["explanation"] is None
