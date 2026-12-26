"""Password and token helpers for NESE named-user authentication."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets

PASSWORD_ITERATIONS = 600_000
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 256
USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")


class AuthenticationError(ValueError):
    """A safe authentication or account-management error."""


def normalize_username(value: object) -> str:
    if not isinstance(value, str):
        raise AuthenticationError("Username must be text.")
    username = value.strip().lower()
    if not USERNAME_PATTERN.fullmatch(username):
        raise AuthenticationError(
            "Username must be 3-64 characters and use letters, numbers, '.', '_' or '-'."
        )
    return username


def validate_password(value: object) -> str:
    if not isinstance(value, str):
        raise AuthenticationError("Password must be text.")
    if not PASSWORD_MIN_LENGTH <= len(value) <= PASSWORD_MAX_LENGTH:
        raise AuthenticationError(
            f"Password must contain {PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters."
        )
    if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
        raise AuthenticationError("Password must contain at least one letter and one number.")
    return value


def hash_password(password: str) -> str:
    password = validate_password(password)
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS, dklen=32
    )
    return "$".join((
        "pbkdf2_sha256",
        str(PASSWORD_ITERATIONS),
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(digest).decode("ascii"),
    ))


def verify_password(password: object, encoded: object) -> bool:
    if (
        not isinstance(password, str)
        or len(password) > PASSWORD_MAX_LENGTH
        or not isinstance(encoded, str)
    ):
        return False
    try:
        algorithm, rounds_text, salt_text, digest_text = encoded.split("$", 3)
        rounds = int(rounds_text)
        if algorithm != "pbkdf2_sha256" or not 100_000 <= rounds <= 2_000_000:
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_text.encode("ascii"))
        if len(salt) != 16 or len(expected) != 32:
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, rounds, dklen=32
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, UnicodeError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


_DUMMY_HASH = hash_password("NESE-Dummy-Password-Not-A-Login-123")


def verify_unknown_user(password: object) -> None:
    verify_password(password, _DUMMY_HASH)
