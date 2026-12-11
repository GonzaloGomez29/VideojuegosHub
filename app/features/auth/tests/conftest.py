"""Fixtures shared by the two-factor authentication tests."""

import pyotp
import pytest

from app.features.auth import two_factor

START = 1_800_000_000.0  # A fixed instant, aligned to a 30 s TOTP step.


class Clock:
    """Controls the time TwoFactorService sees, so codes are deterministic."""

    def __init__(self):
        self.now = START

    def advance(self, seconds: float = 30) -> None:
        self.now += seconds

    def code(self, secret: str, offset: float = 0) -> str:
        return pyotp.TOTP(secret).at(self.now + offset)

    def wrong_code(self, secret: str) -> str:
        """A well-formed code that no step in the accepted window produces."""
        valid = {self.code(secret, o) for o in (-30, 0, 30)}
        return next(f"{n:06d}" for n in range(1_000_000) if f"{n:06d}" not in valid)


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(two_factor, "_now", lambda: c.now)
    return c
