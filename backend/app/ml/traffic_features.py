"""Feature step of the traffic model.

Same logic as features.py in the ML team's notebook
(indushield_traffic_model_v2). The saved model depends on it: change it
only together with a retrained model.
"""

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin


SKIP = ["src_ip", "dst_ip", "src_port", "dst_port", "label", "type"]


class Features(BaseEstimator, TransformerMixin):
    def fit(self, X, y=None):
        cols = [c for c in X.columns if c not in SKIP]
        self.num_ = [c for c in cols if pd.api.types.is_numeric_dtype(X[c])]
        self.cat_ = [c for c in cols if c not in self.num_]
        self.values_ = {
            c: sorted(X[c].astype(str).unique())
            for c in self.cat_ if X[c].nunique() < 50
        }
        self.ports_ = (
            X["dst_port"].astype(int).value_counts(normalize=True).to_dict()
        )
        self.combos_ = self._combo(X).value_counts(normalize=True).to_dict()
        return self

    def _combo(self, X):
        return (
            X["proto"].astype(str)
            + X["service"].astype(str)
            + X["conn_state"].astype(str)
        )

    def transform(self, X):
        out = {}

        for c in self.num_:
            out[c] = np.log1p(
                pd.to_numeric(X[c], errors="coerce").fillna(0).clip(lower=0)
            )

        for c in ["dns_query", "http_uri", "ssl_subject"]:
            if c in self.cat_:
                text = X[c].astype(str)
                out[c + "_len"] = text.str.len().where(text != "-", 0)

        for c, values in self.values_.items():
            for v in values:
                out[f"{c}={v}"] = (X[c].astype(str) == v).astype(float)

        port = X["dst_port"].astype(int)
        out["port"] = np.where(
            port < 1024, port, np.where(port < 49152, -1, -2)
        )
        out["port_common"] = port.map(self.ports_).fillna(0)
        out["combo_common"] = self._combo(X).map(self.combos_).fillna(0)
        return pd.DataFrame(out, index=X.index)
