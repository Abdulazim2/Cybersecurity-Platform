"""Turn a model's stored explanation into one shape the dashboard can draw.

The ML team stores each prediction's explanation as given
(``Prediction.shap_explanation``). This module reads it, checks it and
returns a normalized view, or None when the shape is not recognized, in
which case the dashboard shows the raw JSON instead.

Accepted shapes (see docs/ML_INTEGRATION.md):

1. Recommended::

       {"method": "shap", "base_value": 0.07,
        "contributions": [{"feature": "Trate", "value": 4200,
                           "contribution": 0.31}, ...],
        "summary": "optional plain-language reason"}

2. Arrays, as the shap library produces them::

       {"feature_names": [...], "shap_values": [...],
        "feature_values": [...], "base_value": 0.07}

3. A flat mapping of feature name to contribution: {"Trate": 0.31, ...}

A positive contribution pushes the model toward its predicted label, a
negative one pushes away from it.
"""

import math
from typing import Any


MAX_CONTRIBUTIONS = 15
MAX_FEATURE_NAME_LENGTH = 100
MAX_VALUE_LENGTH = 100
MAX_SUMMARY_LENGTH = 500
SUMMARY_TOP_FEATURES = 3


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _clean_feature(name: Any) -> str | None:
    if not isinstance(name, str):
        return None

    name = name.strip()

    if not name or len(name) > MAX_FEATURE_NAME_LENGTH:
        return None

    return name


def _clean_value(value: Any) -> str | float | None:
    # Feature values are shown next to the name ("Dport = 502").
    if _is_number(value):
        return value

    if isinstance(value, str) and value.strip():
        return value.strip()[:MAX_VALUE_LENGTH]

    return None


def _entry(feature: Any, contribution: Any, value: Any = None) -> dict | None:
    name = _clean_feature(feature)

    if name is None or not _is_number(contribution):
        return None

    return {
        "feature": name,
        "contribution": float(contribution),
        "value": _clean_value(value),
    }


def _read_entries(raw: dict) -> list[dict] | None:
    contributions = raw.get("contributions")

    if isinstance(contributions, list):
        return [
            item for item in (
                _entry(
                    entry.get("feature"),
                    entry.get("contribution"),
                    entry.get("value"),
                )
                for entry in contributions
                if isinstance(entry, dict)
            )
            if item is not None
        ]

    names = raw.get("feature_names")
    values = raw.get("shap_values")

    if isinstance(names, list) and isinstance(values, list):
        if len(names) != len(values):
            return None

        feature_values = raw.get("feature_values")

        if not isinstance(feature_values, list) or (
            len(feature_values) != len(names)
        ):
            feature_values = [None] * len(names)

        return [
            item for item in (
                _entry(name, value, feature_value)
                for name, value, feature_value in zip(
                    names, values, feature_values
                )
            )
            if item is not None
        ]

    # Flat mapping: every value must be a number, or it is not this shape.
    if raw and all(_is_number(value) for value in raw.values()):
        return [
            item for item in (
                _entry(name, value) for name, value in raw.items()
            )
            if item is not None
        ]

    return None


def _feature_text(entry: dict) -> str:
    if entry["value"] is None:
        return entry["feature"]

    return f"{entry['feature']} = {entry['value']}"


def _summary(entries: list[dict], label: str | None) -> str:
    supporting = [entry for entry in entries if entry["contribution"] > 0]

    if not supporting:
        return "No feature pushed the model toward this result."

    reasons = ", ".join(
        f"{_feature_text(entry)} ({entry['contribution']:+.2f})"
        for entry in supporting[:SUMMARY_TOP_FEATURES]
    )
    target = f"'{label.strip()}'" if label and label.strip() else "this result"

    return f"Main reasons for {target}: {reasons}."


def normalize_explanation(raw: Any, label: str | None = None) -> dict | None:
    """Normalized explanation for display, or None if not recognized."""

    if not isinstance(raw, dict):
        return None

    entries = _read_entries(raw)

    if not entries:
        return None

    entries.sort(key=lambda entry: abs(entry["contribution"]), reverse=True)
    shown = entries[:MAX_CONTRIBUTIONS]

    method = raw.get("method")
    method = (
        method.strip().lower()[:30]
        if isinstance(method, str) and method.strip()
        else "shap"
    )

    base_value = raw.get("base_value")
    summary = raw.get("summary")

    if isinstance(summary, str) and summary.strip():
        summary = summary.strip()[:MAX_SUMMARY_LENGTH]
    else:
        summary = _summary(shown, label)

    return {
        "method": method,
        "base_value": float(base_value) if _is_number(base_value) else None,
        "contributions": shown,
        "omitted": len(entries) - len(shown),
        "summary": summary,
    }
