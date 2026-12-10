from app.services.risk_service import classify_label


def evaluate_prediction_severity(prediction):
    """
    Evaluate a prediction and return its notification severity.
    Returns None when no security alert should be generated.

    Severity comes only from the validated prediction label, using the
    same label classes as risk scoring. Raw model output
    (``prediction_output``), including any nested ``status`` value,
    never raises severity. Unknown or missing labels produce no
    automatic alert until the ML team approves a mapping.
    """

    threat_class = classify_label(prediction.prediction_label)

    if threat_class == "attack":
        return "critical"

    if threat_class == "suspicious":
        return "warning"

    return None
