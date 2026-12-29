"""SHAP explanations for the two anomaly models.

These models learned from normal records only, so a result is explained by
comparing the record with a similar normal one kept inside the model: each
factor's contribution is how much the anomaly score moves, on average, when
that factor changes from the normal record's value to this record's.

Columns that describe one thing (packets and bytes sent, all DNS fields,
...) change together as one factor. Changing them one by one would score
connections that cannot exist, and the traffic model rates those millions
of times higher than any real one.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd
import shap


logger = logging.getLogger(__name__)

# Each explanation scores the model about a hundred times.
MAX_EXPLAINED = 200
ROUNDS = 4
CANDIDATES = 5


@dataclass(frozen=True)
class Factors:
    # Factor name -> the model's columns it covers. Others stand alone.
    groups: dict[str, tuple[str, ...]]
    # Text shown as the factor's value, for factors covering many columns.
    describe: dict[str, Callable[[pd.Series], str]]
    # Puts scores on a scale where contributions can be compared, given the
    # highest score that matters for this record.
    scale: Callable[[np.ndarray, float], np.ndarray]


def _connection(row: pd.Series) -> str:
    service = "" if row["service"] == "-" else f" {row['service']}"
    return f"{row['proto']}{service}, state {row['conn_state']}"


def _volume(packets: str, size: str) -> Callable[[pd.Series], str]:
    return lambda row: f"{row[packets]:,.0f} packets, {row[size]:,.0f} bytes"


def _text(*columns: str) -> Callable[[pd.Series], str]:
    def describe(row: pd.Series) -> str:
        parts = [str(row[name]) for name in columns if name in row]
        return " ".join(part for part in parts if part != "-") or "none"

    return describe


TRAFFIC = Factors(
    groups={
        "connection_type": ("proto", "service", "conn_state", "combo_common"),
        "destination_port": ("port", "port_common"),
        "data_sent": ("src_bytes", "src_pkts", "src_ip_bytes"),
        "data_received": ("dst_bytes", "dst_pkts", "dst_ip_bytes"),
        "dns_details": ("dns_",),
        "web_details": ("http_",),
        "encryption_details": ("ssl_",),
        "protocol_errors": ("weird_",),
    },
    describe={
        "connection_type": _connection,
        "destination_port": lambda row: str(row["dst_port"]),
        "data_sent": _volume("src_pkts", "src_bytes"),
        "data_received": _volume("dst_pkts", "dst_bytes"),
        "dns_details": _text("dns_query"),
        "web_details": _text("http_method", "http_uri"),
        "encryption_details": _text("ssl_version", "ssl_cipher"),
        "protocol_errors": _text("weird_name"),
    },
    # Half-changed records can score billions, so scores are read on a log
    # scale and stop at the highest one that matters.
    scale=lambda score, highest: np.log1p(np.clip(score, -1, highest) + 1),
)

AUTHORIZATION = Factors(
    groups={}, describe={}, scale=lambda score, highest: score
)


def _dense(matrix) -> np.ndarray:
    return np.asarray(matrix.toarray() if hasattr(matrix, "toarray") else matrix)


def _factor_of(column: str, frame: pd.DataFrame, factors: Factors) -> str:
    """The factor a transformed column ("cat__auth_NTLM") belongs to."""

    column = column.removeprefix("num__").removeprefix("cat__")

    for factor, members in factors.groups.items():
        if any(
            column.startswith(member) if member.endswith("_")
            else column.split("=")[0] == member
            for member in members
        ):
            return factor

    if column in frame:
        return column

    # One-hot columns: "auth_NTLM" or "auth=NTLM" belong to "auth".
    return max(
        (name for name in frame if column.startswith((f"{name}_", f"{name}="))),
        key=len, default=column,
    )


def _normal_rows(model) -> np.ndarray:
    """Typical normal records the model kept from training, as it sees them.

    Some training records were odd themselves. Compared with one of those,
    an alert would seem to have no reason.
    """

    if hasattr(model, "_fit_X"):
        oddness = -model.negative_outlier_factor_
        return _dense(model._fit_X)[oddness <= np.median(oddness)]

    rows = _dense(model.support_vectors_)
    # These lie on or outside the edge of normal: keep the least unusual.
    order = np.argsort(-model.decision_function(rows))
    return rows[order[:CANDIDATES]]


def explain_anomalies(
    bundle: dict, frame: pd.DataFrame, labels: list[str], factors: Factors
) -> list[dict | None]:
    """One explanation per row, for the label it was given.

    A failed explanation must not cost the prediction, so it is logged and
    left out.
    """

    if frame.empty:
        return []

    try:
        pipe = bundle["pipe"]
        first, model = pipe.steps[0][1], pipe.steps[-1][1]
        rows = _dense(pipe[:-1].transform(frame))
        head = first.transform(frame.iloc[:1])
        columns = (
            list(head.columns) if isinstance(head, pd.DataFrame)
            else list(first.get_feature_names_out())
        )
        owners = [_factor_of(name, frame, factors) for name in columns]
        normal = _normal_rows(model)

        return [
            _explain(
                model, bundle, factors, owners, normal, row,
                frame.iloc[index], 1 if labels[index] != "normal" else -1,
            )
            for index, row in enumerate(rows)
        ]
    except Exception:
        logger.exception("Could not explain the predictions")
        return [None] * len(frame)


def _explain(
    model, bundle, factors, owners, normal, row, record, sign
) -> dict | None:
    similar = normal[np.argmin(((normal - row) ** 2).sum(axis=1))]
    changed = row != similar
    # Factors equal in both records contribute nothing.
    names = [
        name for name in dict.fromkeys(owners)
        if any(changed[i] for i, owner in enumerate(owners) if owner == name)
    ]

    if not names:
        return None

    position = {name: index for index, name in enumerate(names)}
    # Columns of unchanged factors read the extra, always-off switch.
    switch = np.array([position.get(owner, len(names)) for owner in owners])

    highest = max(
        float(bundle["attack"]), float(-model.decision_function([row])[0])
    )

    def score(switches: np.ndarray) -> np.ndarray:
        padded = np.hstack([switches, np.zeros((len(switches), 1))])
        mixed = np.where(padded[:, switch] > 0, row, similar)
        return sign * factors.scale(-model.decision_function(mixed), highest)

    count = len(names)
    result = shap.explainers.Permutation(
        score, np.zeros((1, count)), seed=0
    )(np.ones((1, count)), max_evals=ROUNDS * (2 * count + 1), silent=True)

    contributions = []

    for name, contribution in zip(names, result.values[0]):
        describe = factors.describe.get(name)
        value = describe(record) if describe else record[name]

        if not isinstance(value, str):
            value = round(float(value), 4)

        contributions.append({
            "feature": name,
            "value": value,
            "contribution": float(contribution),
        })

    return {
        "method": "shap",
        "base_value": float(np.ravel(result.base_values)[0]),
        "contributions": contributions,
    }
