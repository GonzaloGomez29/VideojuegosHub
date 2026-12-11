"""Unit tests for TOTP code checking — no database."""

import pytest

from app.features.auth.two_factor import TwoFactorService

pytestmark = pytest.mark.unit

SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"


def test_totp_accepts_clock_drift_only_within_30_seconds(clock):
    check = TwoFactorService._totp_is_valid
    assert check(SECRET, clock.code(SECRET)) is True
    assert check(SECRET, clock.code(SECRET, -30)) is True
    assert check(SECRET, clock.code(SECRET, +30)) is True
    assert check(SECRET, clock.code(SECRET, +60)) is False
    assert check(SECRET, "abc123") is False
