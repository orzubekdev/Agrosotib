"""bcrypt password hashing for admin accounts (Phase 11) — the marketplace's
own `users` table has no password at all (phone+OTP only); this is scoped
to `AdminUser.password_hash` exclusively.
"""

from passlib.context import CryptContext

from app.core.exceptions import WeakPasswordError

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Phase 20 spec §35 — a deliberately short, high-signal blocklist (the
# world's most-breached passwords, per every major published breach-corpus
# analysis) rather than a downloaded 10k+/rockyou-scale wordlist: the
# `min_length` check below already rules out most weak short passwords, so
# this only needs to catch the handful of common strings that happen to
# also be >=8 characters.
_COMMON_PASSWORDS = frozenset(
    {
        "password",
        "password1",
        "password123",
        "12345678",
        "123456789",
        "1234567890",
        "qwertyuiop",
        "qwerty123",
        "administrator",
        "admin12345",
        "admin1234",
        "letmein123",
        "welcome123",
        "iloveyou1",
        "monkey123",
        "football1",
        "changeme1",
        "changeme123",
        "abc123456",
        "sunshine1",
        "princess1",
        "trustno1",
        "superman1",
        "starwars1",
    }
)

MIN_PASSWORD_LENGTH = 8


def validate_password_strength(raw_password: str) -> None:
    """Raises `WeakPasswordError` for a too-short or commonly-breached
    password. Called at every point an admin's password is set/reset — not
    at login, where the existing password (set before this check existed,
    or simply not in the blocklist) must still be accepted."""
    if len(raw_password) < MIN_PASSWORD_LENGTH:
        raise WeakPasswordError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    if raw_password.lower() in _COMMON_PASSWORDS:
        raise WeakPasswordError("This password is too common — choose a less predictable one")


def hash_password(raw_password: str) -> str:
    return _pwd_context.hash(raw_password)


def verify_password(raw_password: str, password_hash: str) -> bool:
    return _pwd_context.verify(raw_password, password_hash)
