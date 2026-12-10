import jwt

from datetime import datetime, timedelta, timezone
from pwdlib import PasswordHash

from app.core.config import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    JWT_ALGORITHM,
    SECRET_KEY,
)


# Password hashing configuration
password_hash = PasswordHash.recommended()

ALGORITHM = JWT_ALGORITHM
ACCESS_TOKEN_TYPE = "access"

# Verified against when a login names an unknown user, so a failed
# login takes the same time whether or not the account exists.
_DUMMY_PASSWORD_HASH = password_hash.hash("indushield-timing-equalizer")


# Hash a password
def hash_password(password: str) -> str:
    return password_hash.hash(password)


# Verify a password
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hash.verify(plain_password, hashed_password)


# Spend the same work as a real password check (anti user enumeration)
def verify_dummy_password(plain_password: str) -> None:
    password_hash.verify(plain_password, _DUMMY_PASSWORD_HASH)


# Create JWT access token
def create_access_token(data: dict) -> str:
    to_encode = data.copy()

    issued_at = datetime.now(timezone.utc)
    expire = issued_at + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({
        "exp": expire,
        "iat": issued_at,
        "type": ACCESS_TOKEN_TYPE
    })

    token = jwt.encode(
        to_encode,
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    return token


# Verify JWT access token
def decode_access_token(token: str):
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]}
        )

    except jwt.InvalidTokenError:
        return None

    # Tokens without a type claim are accepted for backward compatibility
    # with tokens issued before it was added; any other type is rejected.
    if payload.get("type", ACCESS_TOKEN_TYPE) != ACCESS_TOKEN_TYPE:
        return None

    return payload

# ==========================================
# Factory Sensor Security
# ==========================================

import secrets
import hashlib
import hmac


# Generate a secure random token for a factory sensor
# The prefix makes leaked tokens easy to spot (for example by secret
# scanners); 32 random bytes keep them unguessable.
SENSOR_TOKEN_PREFIX = "isk_"


def generate_sensor_token() -> str:
    return SENSOR_TOKEN_PREFIX + secrets.token_urlsafe(32)


def sensor_token_hint(token: str) -> str:
    return token[-4:]


# Hash a sensor token using SHA-256
def hash_sensor_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# Verify a sensor token against its stored hash
def verify_sensor_token(token: str, stored_hash: str) -> bool:
    if not token or not stored_hash:
        return False

    token_hash = hash_sensor_token(token)

    return hmac.compare_digest(token_hash, stored_hash)
