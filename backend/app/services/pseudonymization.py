"""Pseudonymize identifiers in uploaded data before it is stored.

The proposal commits to anonymizing IP addresses, usernames and other
identifiers (Personal Data Protection Law No. 151/2020). Each identifier is
replaced by a keyed hash (HMAC-SHA256) token:

    10.0.0.5  ->  ip-3f9a1c0b7d2e
    m.hassan  ->  user-a41b09c3e8f7

- The same value in the same company always gets the same token, so
  analysts and models can still correlate events ("this host again").
- The company's database id is part of every token. Never renumber the
  company: tokens already stored would stop matching new ones.
- Without the key, tokens cannot be reversed or recomputed. An admin who
  knows a real value can compute its token (lookup endpoint) to search for
  it, which supports incident response without storing the real value.

Free text (system log messages) is scanned for IP addresses only; names
written inside free text cannot be found reliably and are left as is.
"""

import hashlib
import hmac
import ipaddress
import re

from sqlalchemy.orm import Session

from app.core import config
from app.services.company import get_company


TOKEN_HEX_LENGTH = 12  # 48 bits: collisions are negligible per company

# Fields holding identifiers, per dataset type: field -> kind.
IDENTIFIER_FIELDS = {
    "traffic_logs": {"source_ip": "ip", "destination_ip": "ip"},
    "iot_logs": {"source_ip": "ip"},
    "authorization_logs": {"username": "user", "source_ip": "ip"},
    "system_logs": {},
}

# Free-text fields scanned for embedded IP addresses.
FREE_TEXT_FIELDS = {"system_logs": ("message",)}

_IPV4 = r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"
_IPV6 = r"(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])"
_IP_PATTERN = re.compile(f"{_IPV4}|{_IPV6}")


class Pseudonymizer:
    def __init__(self, key: bytes, company_id: int):
        self._key = key
        self._company_id = company_id

    def token(self, kind: str, value) -> str:
        canonical = str(value).strip()

        if kind == "ip":
            canonical = str(ipaddress.ip_address(canonical))
        elif kind == "user":
            # Account names are usually case-insensitive (Windows, AD).
            canonical = canonical.lower()
        else:
            raise ValueError(f"Unknown identifier kind: {kind}")

        message = f"{self._company_id}:{kind}:{canonical}".encode("utf-8")
        digest = hmac.new(self._key, message, hashlib.sha256).hexdigest()

        return f"{kind}-{digest[:TOKEN_HEX_LENGTH]}"

    def scrub_text(self, text: str) -> str:
        def replace(match):
            candidate = match.group(0)

            try:
                return self.token("ip", candidate)
            except ValueError:
                return candidate  # looked like an IP but is not one

        return _IP_PATTERN.sub(replace, text)

    def records(self, records: list[dict], dataset_type: str) -> list[dict]:
        fields = IDENTIFIER_FIELDS.get(dataset_type, {})
        text_fields = FREE_TEXT_FIELDS.get(dataset_type, ())

        result = []

        for record in records:
            record = dict(record)

            for field, kind in fields.items():
                value = record.get(field)

                if value is not None and str(value).strip():
                    record[field] = self.token(kind, value)

            for field in text_fields:
                value = record.get(field)

                if isinstance(value, str):
                    record[field] = self.scrub_text(value)

            result.append(record)

        return result


def get_pseudonymizer(db: Session) -> Pseudonymizer | None:
    """The company's pseudonymizer, or None when no key is configured."""

    if config.PSEUDONYMIZATION_KEY is None:
        return None

    return Pseudonymizer(config.PSEUDONYMIZATION_KEY, get_company(db).id)
