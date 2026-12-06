from types import SimpleNamespace

import pytest

from app.services.prediction_evaluator import evaluate_prediction_severity


@pytest.mark.parametrize(
    "label, output, expected",
    [
        ("malicious", None, "critical"),
        ("attack", None, "critical"),
        # Raw model output never sets severity on its own.
        (None, {"status": "threat"}, None),
        ("normal", {"status": "critical"}, None),
        ("unknown-label", {"status": "attack"}, None),
        (" CRITICAL ", None, "critical"),
        ("suspicious", None, "warning"),
        (None, {"status": "anomaly"}, None),
        ("normal", {"status": "normal"}, None),
        (None, {}, None),
        (None, ["malicious"], None),
    ],
)
def test_prediction_severity(label, output, expected):
    prediction = SimpleNamespace(
        prediction_label=label,
        prediction_output=output
    )

    result = evaluate_prediction_severity(prediction)

    assert result == expected
