"""Tests for pseudonymizing identifiers in uploaded datasets."""

import json
import re

import pytest

from app.core import config
from app.services.pseudonymization import Pseudonymizer
from test_rbac import (  # noqa: F401
    make_headers,
    test_environment,
)


KEY = b"unit-test-pseudonymization-key-0123456789"
TOKEN = re.compile(r"^(ip|user)-[0-9a-f]{12}$")


# ---------------------------------------------------------------- tokens


def test_tokens_are_stable_and_shaped():
    pseudonymizer = Pseudonymizer(KEY, company_id=1)

    first = pseudonymizer.token("ip", "10.0.0.5")

    assert TOKEN.match(first)
    assert first.startswith("ip-")
    assert pseudonymizer.token("ip", " 10.0.0.5 ") == first
    assert pseudonymizer.token("ip", "10.0.0.6") != first


def test_equivalent_values_share_a_token():
    pseudonymizer = Pseudonymizer(KEY, company_id=1)

    assert pseudonymizer.token("ip", "2001:db8::1") == (
        pseudonymizer.token("ip", "2001:0db8:0000::0001")
    )
    assert pseudonymizer.token("user", "M.Hassan") == (
        pseudonymizer.token("user", "m.hassan")
    )


def test_tokens_differ_between_companies_and_keys():
    value = "10.0.0.5"

    company1 = Pseudonymizer(KEY, company_id=1).token("ip", value)
    company2 = Pseudonymizer(KEY, company_id=2).token("ip", value)
    other_key = Pseudonymizer(KEY + b"x", company_id=1).token("ip", value)

    assert len({company1, company2, other_key}) == 3


def test_token_does_not_contain_the_value():
    token = Pseudonymizer(KEY, company_id=1).token("user", "admin")

    assert "admin" not in token


@pytest.mark.parametrize(
    "kind, value", [("ip", "999.1.1.1"), ("ip", "host-01"), ("x", "a")]
)
def test_invalid_values_are_rejected(kind, value):
    with pytest.raises(ValueError):
        Pseudonymizer(KEY, company_id=1).token(kind, value)


def test_free_text_ip_addresses_are_replaced():
    pseudonymizer = Pseudonymizer(KEY, company_id=1)
    ip_token = pseudonymizer.token("ip", "192.168.1.20")

    text = pseudonymizer.scrub_text(
        "Failed login from 192.168.1.20 at 10:20:30, agent 1.2.3, "
        "bad 999.1.1.1, v6 fe80::1"
    )

    assert "192.168.1.20" not in text
    assert ip_token in text
    assert "10:20:30" in text  # a time, not an address
    assert "1.2.3" in text  # a version, not an address
    assert "999.1.1.1" in text  # looks like one but is not valid
    assert "fe80::1" not in text


def test_records_replace_only_identifier_fields():
    pseudonymizer = Pseudonymizer(KEY, company_id=1)
    original = [
        {
            "timestamp": "2026-12-10T10:00:00",
            "username": "Admin",
            "source_ip": "10.0.0.5",
            "action": "login",
            "status": "failed",
        }
    ]

    result = pseudonymizer.records(original, "authorization_logs")

    assert result[0]["username"] == pseudonymizer.token("user", "admin")
    assert result[0]["source_ip"] == pseudonymizer.token("ip", "10.0.0.5")
    assert result[0]["action"] == "login"
    assert result[0]["status"] == "failed"
    # The caller's records are not modified.
    assert original[0]["username"] == "Admin"


# ---------------------------------------------------------------- config


@pytest.mark.parametrize(
    "value, message",
    [
        ("short", "at least"),
        ("replace_with_another_long_random_secret_of_32_chars", "placeholder"),
    ],
)
def test_bad_keys_are_refused(monkeypatch, value, message):
    monkeypatch.setenv("PSEUDONYMIZATION_KEY", value)

    with pytest.raises(RuntimeError, match=message):
        config._read_pseudonymization_key()


def test_key_must_differ_from_secret_key(monkeypatch):
    monkeypatch.setenv("PSEUDONYMIZATION_KEY", config.SECRET_KEY)

    with pytest.raises(RuntimeError, match="differ"):
        config._read_pseudonymization_key()


def test_unset_key_disables(monkeypatch):
    monkeypatch.delenv("PSEUDONYMIZATION_KEY", raising=False)

    assert config._read_pseudonymization_key() is None


# ---------------------------------------------------------------- API


TRAFFIC = [
    {
        "timestamp": "2026-12-10T10:00:00",
        "source_ip": "10.0.0.5",
        "destination_ip": "10.0.0.20",
        "protocol": "tcp",
        "packet_count": 12,
        "destination_port": 502,
    }
]


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(config, "PSEUDONYMIZATION_KEY", KEY)


@pytest.fixture
def disabled(monkeypatch):
    monkeypatch.setattr(config, "PSEUDONYMIZATION_KEY", None)


def upload(client, data):
    response = client.post(
        "/data-upload/",
        headers=make_headers(data["admin_id"]),
        data={
            "factory_id": str(data["factory_id"]),
            "dataset_type": "traffic_logs",
        },
        files={
            "file": ("flows.json", json.dumps(TRAFFIC), "application/json")
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_upload_stores_tokens_when_enabled(test_environment, enabled):
    client, data = test_environment

    uploaded = upload(client, data)
    record = uploaded["records"][0]

    assert uploaded["pseudonymized"] is True
    assert record["source_ip"] == Pseudonymizer(
        KEY, data["company_id"]
    ).token("ip", "10.0.0.5")
    assert TOKEN.match(record["destination_ip"])
    assert record["destination_port"] == 502
    assert "10.0.0.5" not in json.dumps(uploaded)

    listed = client.get(
        "/data-upload/", headers=make_headers(data["analyst_id"])
    ).json()
    assert listed[0]["pseudonymized"] is True


def test_upload_keeps_values_when_disabled(test_environment, disabled):
    client, data = test_environment

    uploaded = upload(client, data)

    assert uploaded["pseudonymized"] is False
    assert uploaded["records"][0]["source_ip"] == "10.0.0.5"


def test_admin_lookup_matches_stored_token(test_environment, enabled):
    client, data = test_environment
    stored = upload(client, data)["records"][0]["source_ip"]

    response = client.post(
        "/privacy/pseudonym",
        json={"kind": "ip", "value": "10.0.0.5"},
        headers=make_headers(data["admin_id"]),
    )

    assert response.status_code == 200
    assert response.json() == {"token": stored}


def test_lookup_is_admin_only(test_environment, enabled):
    client, data = test_environment

    response = client.post(
        "/privacy/pseudonym",
        json={"kind": "ip", "value": "10.0.0.5"},
        headers=make_headers(data["analyst_id"]),
    )

    assert response.status_code == 403


def test_lookup_errors(test_environment, enabled, monkeypatch):
    client, data = test_environment
    admin = make_headers(data["admin_id"])

    invalid = client.post(
        "/privacy/pseudonym", json={"kind": "ip", "value": "host"},
        headers=admin,
    )
    assert invalid.status_code == 422

    chosen_company = client.post(
        "/privacy/pseudonym",
        json={
            "kind": "ip", "value": "10.0.0.5",
            "company_id": data["company_id"],
        },
        headers=make_headers(data["super_admin_id"]),
    )
    assert chosen_company.status_code == 422

    monkeypatch.setattr(config, "PSEUDONYMIZATION_KEY", None)
    off = client.post(
        "/privacy/pseudonym", json={"kind": "ip", "value": "10.0.0.5"},
        headers=admin,
    )
    assert off.status_code == 409


def test_super_admin_can_look_up_tokens(test_environment, enabled):
    client, data = test_environment

    response = client.post(
        "/privacy/pseudonym",
        json={"kind": "user", "value": "ops"},
        headers=make_headers(data["super_admin_id"]),
    )

    assert response.json()["token"] == Pseudonymizer(
        KEY, data["company_id"]
    ).token("user", "ops")


def test_privacy_status(test_environment, enabled):
    client, data = test_environment

    status = client.get(
        "/privacy/status", headers=make_headers(data["analyst_id"])
    ).json()

    assert status["pseudonymization_enabled"] is True
    assert status["pseudonymized_fields"]["authorization_logs"] == [
        "source_ip", "username",
    ]
