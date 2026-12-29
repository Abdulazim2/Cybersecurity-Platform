"""Central, validated application settings read from the environment.

Every security-relevant setting lives here so it is validated once at
startup instead of being read ad hoc across modules.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


MIN_SECRET_KEY_LENGTH = 32

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _read_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)

    if value is None or not value.strip():
        return default

    normalized = value.strip().lower()

    if normalized in {"1", "true", "yes", "on"}:
        return True

    if normalized in {"0", "false", "no", "off"}:
        return False

    raise RuntimeError(f"{name} must be a boolean (true/false)")


def _read_int(name: str, default: int, minimum: int, maximum: int) -> int:
    value = os.getenv(name)

    if value is None or not value.strip():
        return default

    try:
        number = int(value)
    except ValueError:
        raise RuntimeError(f"{name} must be an integer") from None

    if not minimum <= number <= maximum:
        raise RuntimeError(
            f"{name} must be between {minimum} and {maximum}"
        )

    return number


def _read_list(name: str, default: tuple[str, ...]) -> list[str]:
    value = os.getenv(name)

    if value is None or not value.strip():
        return list(default)

    items = [item.strip() for item in value.split(",") if item.strip()]

    if "*" in items:
        # Credentials are allowed for CORS, so a wildcard is never safe.
        raise RuntimeError(f"{name} must not contain '*'")

    return items


def _read_secret_key() -> str:
    secret_key = os.getenv("SECRET_KEY")

    if not secret_key:
        raise RuntimeError("SECRET_KEY is missing from environment variables")

    if secret_key.startswith("replace_with_"):
        raise RuntimeError(
            "SECRET_KEY still holds the .env.example placeholder"
        )

    if len(secret_key) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(
            "SECRET_KEY must be at least "
            f"{MIN_SECRET_KEY_LENGTH} characters long"
        )

    return secret_key


def _read_pseudonymization_key() -> bytes | None:
    """Key for pseudonymizing identifiers in uploaded data (optional).

    Unset: identifiers are stored as uploaded. The key must differ from
    SECRET_KEY, so rotating the login key never changes pseudonyms.
    """

    key = os.getenv("PSEUDONYMIZATION_KEY", "").strip()

    if not key:
        return None

    if key.startswith("replace_with_"):
        raise RuntimeError(
            "PSEUDONYMIZATION_KEY still holds the .env.example placeholder"
        )

    if len(key) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(
            "PSEUDONYMIZATION_KEY must be at least "
            f"{MIN_SECRET_KEY_LENGTH} characters long"
        )

    if key == os.getenv("SECRET_KEY"):
        raise RuntimeError("PSEUDONYMIZATION_KEY must differ from SECRET_KEY")

    return key.encode("utf-8")


def _read_database_url() -> str:
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is missing from environment variables"
        )

    return database_url


DATABASE_URL = _read_database_url()

SECRET_KEY = _read_secret_key()
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = _read_int(
    "ACCESS_TOKEN_EXPIRE_MINUTES", default=30, minimum=1, maximum=1440
)

CORS_ORIGINS = _read_list("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)

# Interactive API docs (/docs, /redoc, /openapi.json).
# Turn off in production deployments.
ENABLE_API_DOCS = _read_bool("ENABLE_API_DOCS", default=True)

# Brute-force protection for /auth/login.
LOGIN_MAX_FAILED_ATTEMPTS = _read_int(
    "LOGIN_MAX_FAILED_ATTEMPTS", default=5, minimum=1, maximum=100
)
LOGIN_LOCKOUT_SECONDS = _read_int(
    "LOGIN_LOCKOUT_SECONDS", default=900, minimum=1, maximum=86400
)


# Optional "module:factory" path of the trained model adapter. The module
# must live in ML_ADAPTER_PACKAGE. Empty means no model is configured.
PSEUDONYMIZATION_KEY = _read_pseudonymization_key()

ML_ADAPTER_PACKAGE = "app.ml.adapters"


def _read_ml_model_adapter() -> str | None:
    value = (os.getenv("ML_MODEL_ADAPTER") or "").strip()

    if not value:
        return None

    module_path, separator, attribute = value.partition(":")

    if (
        not separator
        or not attribute.isidentifier()
        or not module_path.startswith(ML_ADAPTER_PACKAGE + ".")
        or not all(
            part.isidentifier() for part in module_path.split(".")
        )
    ):
        raise RuntimeError(
            "ML_MODEL_ADAPTER must look like "
            f"'{ML_ADAPTER_PACKAGE}.<module>:<factory>'"
        )

    return value


ML_MODEL_ADAPTER = _read_ml_model_adapter()

# Folder holding the trained model files (*.joblib, not kept in git).
ML_MODELS_DIR = Path(
    (os.getenv("ML_MODELS_DIR") or "").strip()
    or Path(__file__).resolve().parents[1] / "models"
)
