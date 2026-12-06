def evaluate_prediction_severity(prediction):
    """
    Evaluate a prediction and return its notification severity.
    Returns None when no security alert should be generated.

    Severity comes only from the validated prediction label.
    Raw model output (``prediction_output``), including any nested
    ``status`` value, never raises severity. Unknown or missing labels
    produce no automatic alert until the ML team approves a mapping.
    """

    label = (
        prediction.prediction_label or ""
    ).strip().lower()

    threat_values = {
        "malicious",
        "attack",
        "intrusion",
        "threat",
        "critical"
    }

    suspicious_values = {
        "suspicious",
        "anomaly",
        "abnormal"
    }

    if label in threat_values:
        return "critical"

    if label in suspicious_values:
        return "warning"

    return None
