"""Load the ML team's joblib files without running arbitrary code.

A joblib file is a pickle: loading it can call any function it names. The
trained models only need the classes listed here, so anything else in the
file is refused. The training environment was scikit-learn 1.6.1; the two
names that no longer resolve are mapped to equivalents below.
"""

import hashlib
import pickle
from collections import UserList
from pathlib import Path
from typing import Any

from joblib import numpy_pickle

from app.ml.traffic_features import Features


class RemainderColumns(UserList):
    """Stands in for a private list class removed after scikit-learn 1.6."""


_REPLACED = {
    # The training notebook saved this class in a file named features.py.
    ("features", "Features"): Features,
    (
        "sklearn.compose._column_transformer", "_RemainderColsList"
    ): RemainderColumns,
}

_ALLOWED = {
    ("app.ml.traffic_features", "Features"),
    ("builtins", "slice"),
    ("joblib.numpy_pickle", "NumpyArrayWrapper"),
    ("numpy", "clip"),
    ("numpy", "dtype"),
    ("numpy", "float64"),
    ("numpy", "ndarray"),
    ("numpy._core.multiarray", "_reconstruct"),
    ("numpy._core.multiarray", "scalar"),
    ("sklearn.compose._column_transformer", "ColumnTransformer"),
    ("sklearn.ensemble._forest", "RandomForestClassifier"),
    ("sklearn.ensemble._iforest", "IsolationForest"),
    ("sklearn.neighbors._lof", "LocalOutlierFactor"),
    ("sklearn.pipeline", "Pipeline"),
    ("sklearn.preprocessing._data", "StandardScaler"),
    ("sklearn.preprocessing._encoders", "OneHotEncoder"),
    ("sklearn.preprocessing._function_transformer", "FunctionTransformer"),
    ("sklearn.svm._classes", "OneClassSVM"),
    ("sklearn.tree._classes", "DecisionTreeClassifier"),
    ("sklearn.tree._classes", "ExtraTreeRegressor"),
    ("sklearn.tree._tree", "Tree"),
}


class _ModelUnpickler(numpy_pickle.NumpyUnpickler):
    def find_class(self, module: str, name: str) -> Any:
        if (module, name) in _REPLACED:
            return _REPLACED[(module, name)]

        if (module, name) in _ALLOWED:
            return super().find_class(module, name)

        raise pickle.UnpicklingError(
            f"Model file uses a class that is not allowed: {module}.{name}"
        )


def file_sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load_model_file(path: Path) -> Any:
    with path.open("rb") as file:
        return _ModelUnpickler(
            str(path), file, ensure_native_byte_order=True
        ).load()
