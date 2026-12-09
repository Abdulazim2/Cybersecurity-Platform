"""Tests for backend security hardening: login brute-force protection,
JWT claim checks, security headers and settings validation."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.api.auth import login_limiter
from app.core import config
from app.core.rate_limit import LoginAttemptLimiter
from app.core.security import (
    ALGORITHM,
    SECRET_KEY,
    create_access_token,
    decode_access_token,
)
from test_rbac import make_headers, test_environment  # noqa: F401


GOOD_LOGIN = {"username": "admin@example.com", "password": "TestPassword123!"}
BAD_LOGIN = {"username": "admin@example.com", "password": "WrongPassword123!"}


def _fail(client, times, form=BAD_LOGIN):
    for _ in range(times):
        assert client.post("/auth/login", data=form).status_code == 401


# ------------------------------------------------------------------
# Login brute-force protection
# ------------------------------------------------------------------

def test_login_is_locked_after_max_failed_attempts(test_environment):
    client, _ = test_environment
    _fail(client, login_limiter.max_attempts)

    response = client.post("/auth/login", data=GOOD_LOGIN)

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    assert "access_token" not in response.json()


def test_login_lock_is_case_insensitive_on_login_name(test_environment):
    client, _ = test_environment
    upper = {**BAD_LOGIN, "username": "ADMIN@example.com"}
    _fail(client, login_limiter.max_attempts, form=upper)

    assert client.post("/auth/login", data=GOOD_LOGIN).status_code == 429


def test_successful_login_clears_failed_attempts(test_environment):
    client, _ = test_environment
    _fail(client, login_limiter.max_attempts - 1)

    assert client.post("/auth/login", data=GOOD_LOGIN).status_code == 200

    # Counter restarted: another max-1 failures still do not lock.
    _fail(client, login_limiter.max_attempts - 1)
    assert client.post("/auth/login", data=GOOD_LOGIN).status_code == 200


def test_unknown_user_failures_are_also_limited(test_environment):
    client, _ = test_environment
    unknown = {"username": "ghost@example.com", "password": "x"}
    _fail(client, login_limiter.max_attempts, form=unknown)

    assert client.post("/auth/login", data=unknown).status_code == 429


def test_lock_on_one_name_does_not_block_other_users(test_environment):
    client, _ = test_environment
    _fail(client, login_limiter.max_attempts)

    response = client.post(
        "/auth/login",
        data={"username": "test_analyst", "password": "wrong"}
    )

    assert response.status_code == 401


def test_limiter_unlocks_after_window(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(
        "app.core.rate_limit.time.monotonic", lambda: clock[0]
    )
    limiter = LoginAttemptLimiter(max_attempts=2, window_seconds=60)

    limiter.register_failure("1.2.3.4", "user")
    limiter.register_failure("1.2.3.4", "user")
    assert limiter.retry_after("1.2.3.4", "user") == 60

    clock[0] += 61
    assert limiter.retry_after("1.2.3.4", "user") == 0


def test_limiter_old_failures_expire_outside_window(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(
        "app.core.rate_limit.time.monotonic", lambda: clock[0]
    )
    limiter = LoginAttemptLimiter(max_attempts=2, window_seconds=60)

    limiter.register_failure("ip", "user")
    clock[0] += 61
    limiter.register_failure("ip", "user")

    assert limiter.retry_after("ip", "user") == 0


def test_limiter_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(LoginAttemptLimiter, "MAX_TRACKED_KEYS", 3)
    limiter = LoginAttemptLimiter(max_attempts=5, window_seconds=60)

    for index in range(10):
        limiter.register_failure("ip", f"user{index}")

    assert len(limiter._records) <= 3


# ------------------------------------------------------------------
# JWT claims
# ------------------------------------------------------------------

def test_access_token_carries_type_and_issued_at():
    payload = decode_access_token(create_access_token({"sub": "1"}))

    assert payload["type"] == "access"
    assert "iat" in payload


def _encode(claims):
    return jwt.encode(claims, SECRET_KEY, algorithm=ALGORITHM)


def _future():
    return datetime.now(timezone.utc) + timedelta(minutes=5)


def test_token_without_expiry_is_rejected():
    assert decode_access_token(_encode({"sub": "1"})) is None


def test_token_without_subject_is_rejected():
    assert decode_access_token(_encode({"exp": _future()})) is None


def test_token_of_another_type_is_rejected():
    token = _encode({"sub": "1", "exp": _future(), "type": "refresh"})

    assert decode_access_token(token) is None


def test_token_signed_with_another_key_is_rejected():
    token = jwt.encode(
        {"sub": "1", "exp": _future()},
        "another-secret-key-that-is-long-enough-123",
        algorithm=ALGORITHM
    )

    assert decode_access_token(token) is None


def test_unsigned_token_is_rejected():
    token = jwt.encode(
        {"sub": "1", "exp": _future()}, key=None, algorithm="none"
    )

    assert decode_access_token(token) is None


def test_api_rejects_refresh_typed_token(test_environment):
    client, data = test_environment
    token = _encode({
        "sub": str(data["admin_id"]), "exp": _future(), "type": "refresh"
    })

    response = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401


# ------------------------------------------------------------------
# Security headers
# ------------------------------------------------------------------

def test_api_responses_carry_security_headers(test_environment):
    client, data = test_environment

    response = client.get("/auth/me", headers=make_headers(data["admin_id"]))

    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]


def test_error_responses_also_carry_security_headers(test_environment):
    client, _ = test_environment

    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_cors_rejects_unknown_origin(test_environment):
    client, _ = test_environment

    response = client.options(
        "/auth/login",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "POST",
        }
    )

    assert "access-control-allow-origin" not in response.headers


def test_cors_allows_configured_origin(test_environment):
    client, _ = test_environment

    response = client.options(
        "/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        }
    )

    assert response.headers["access-control-allow-origin"] == (
        "http://localhost:5173"
    )


# ------------------------------------------------------------------
# Settings validation
# ------------------------------------------------------------------

@pytest.mark.parametrize("value", ["short", "replace_with_" + "x" * 40])
def test_weak_secret_key_is_rejected(monkeypatch, value):
    monkeypatch.setenv("SECRET_KEY", value)

    with pytest.raises(RuntimeError):
        config._read_secret_key()


def test_missing_secret_key_is_rejected(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(RuntimeError):
        config._read_secret_key()


def test_missing_database_url_is_rejected(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError):
        config._read_database_url()


def test_wildcard_cors_origin_is_rejected(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://a.example, *")

    with pytest.raises(RuntimeError):
        config._read_list("CORS_ORIGINS", ())


def test_cors_origins_are_parsed_from_env(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", " https://a.example ,https://b.example,")

    assert config._read_list("CORS_ORIGINS", ()) == [
        "https://a.example",
        "https://b.example",
    ]


@pytest.mark.parametrize("value", ["maybe", "2"])
def test_invalid_boolean_setting_is_rejected(monkeypatch, value):
    monkeypatch.setenv("ENABLE_API_DOCS", value)

    with pytest.raises(RuntimeError):
        config._read_bool("ENABLE_API_DOCS", True)


def test_out_of_range_integer_setting_is_rejected(monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILED_ATTEMPTS", "0")

    with pytest.raises(RuntimeError):
        config._read_int("LOGIN_MAX_FAILED_ATTEMPTS", 5, 1, 100)
