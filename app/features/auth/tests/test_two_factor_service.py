"""Service-level tests for TwoFactorService against the database."""

import pytest

from app import db
from app.features.auth.models import RecoveryCode
from app.features.auth.services import AuthenticationService
from app.features.auth.two_factor import RECOVERY_CODE_COUNT, TwoFactorService

pytestmark = pytest.mark.service


@pytest.fixture
def user(test_client):
    with test_client.application.app_context():
        yield AuthenticationService().create_with_profile(
            email="ana@example.com", password="secretpass", name="Ana", surname="García"
        )


def test_enable_requires_a_valid_code_and_stores_recovery_codes_hashed(user, clock):
    service = TwoFactorService()
    secret = service.generate_secret()

    assert service.enable(user, secret, clock.wrong_code(secret)) is None
    assert user.two_factor_enabled is False

    codes = service.enable(user, secret, clock.code(secret))
    db.session.refresh(user)
    assert user.two_factor_enabled is True
    assert len(codes) == RECOVERY_CODE_COUNT
    stored = {row.code_hash for row in RecoveryCode.query.filter_by(user_id=user.id)}
    assert len(stored) == RECOVERY_CODE_COUNT and stored.isdisjoint(codes)


def test_recovery_code_works_only_once(user, clock):
    service = TwoFactorService()
    secret = service.generate_secret()
    codes = service.enable(user, secret, clock.code(secret))

    assert service.use_recovery_code(user, codes[0]) is True
    assert service.use_recovery_code(user, codes[0]) is False
