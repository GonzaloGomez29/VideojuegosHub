"""HTTP integration tests for two-factor authentication."""

import pytest

from app.features.auth.models import User
from app.features.auth.routes import SETUP_SECRET_KEY
from app.features.auth.services import AuthenticationService
from app.features.auth.two_factor import TwoFactorService

pytestmark = pytest.mark.integration

EMAIL = "ana@example.com"
PASSWORD = "secretpass"


@pytest.fixture
def account(test_client):
    with test_client.application.app_context():
        AuthenticationService().create_with_profile(email=EMAIL, password=PASSWORD, name="Ana", surname="García")
    return test_client


@pytest.fixture
def two_factor_account(account, clock):
    """A user with 2FA enabled. Returns (client, secret, recovery codes)."""
    with account.application.app_context():
        service = TwoFactorService()
        secret = service.generate_secret()
        codes = service.enable(get_user(), secret, clock.code(secret))
    clock.advance()
    return account, secret, codes


def get_user():
    return User.query.filter_by(email=EMAIL).one()


def post_password(client, remember=False):
    data = {"email": EMAIL, "password": PASSWORD}
    if remember:
        data["remember_me"] = "y"
    return client.post("/login", data=data)


def is_logged_in(client):
    return client.get("/profile/summary").status_code == 200


def test_activation_from_the_profile(account, clock):
    post_password(account)
    account.get("/profile/two-factor/setup")
    with account.session_transaction() as sess:
        secret = sess[SETUP_SECRET_KEY]

    account.post("/profile/two-factor/setup", data={"code": clock.wrong_code(secret)})
    with account.application.app_context():
        assert get_user().two_factor_enabled is False

    response = account.post("/profile/two-factor/setup", data={"code": clock.code(secret)})
    assert b"recovery-codes" in response.data
    with account.application.app_context():
        assert get_user().two_factor_enabled is True
    assert is_logged_in(account)


def test_login_with_valid_code(two_factor_account, clock):
    client, secret, _ = two_factor_account
    assert post_password(client).headers["Location"].endswith("/login/two-factor")
    assert not is_logged_in(client)

    client.post("/login/two-factor", data={"code": clock.code(secret)})
    assert is_logged_in(client)


def test_login_with_invalid_code(two_factor_account, clock):
    client, secret, _ = two_factor_account
    post_password(client)
    response = client.post("/login/two-factor", data={"code": clock.wrong_code(secret)})
    assert b"Invalid authentication code" in response.data
    assert not is_logged_in(client)


def test_login_with_recovery_code_works_once(two_factor_account):
    client, _, codes = two_factor_account
    post_password(client)
    client.post("/login/two-factor", data={"code": codes[0]})
    assert is_logged_in(client)
    client.post("/logout")

    post_password(client)
    client.post("/login/two-factor", data={"code": codes[0]})
    assert not is_logged_in(client)


def test_remember_me_cookie_only_after_second_factor(two_factor_account, clock):
    client, secret, _ = two_factor_account
    post_password(client, remember=True)
    assert client.get_cookie("remember_token") is None

    client.post("/login/two-factor", data={"code": clock.code(secret)})
    assert client.get_cookie("remember_token") is not None


def test_remember_me_cookie_from_before_2fa_stops_working(account, clock):
    post_password(account, remember=True)
    old_cookie = account.get_cookie("remember_token").value

    with account.application.app_context():
        service = TwoFactorService()
        secret = service.generate_secret()
        service.enable(get_user(), secret, clock.code(secret))

    # Only the old "remember me" cookie is left: it must not open a session.
    account.delete_cookie("session")
    account.set_cookie("remember_token", old_cookie)
    assert not is_logged_in(account)


def test_deactivation_requires_a_current_code(two_factor_account, clock):
    client, secret, codes = two_factor_account
    post_password(client)
    client.post("/login/two-factor", data={"code": codes[0]})

    client.post("/profile/two-factor/disable", data={"code": clock.wrong_code(secret)})
    with client.application.app_context():
        assert get_user().two_factor_enabled is True

    client.post("/profile/two-factor/disable", data={"code": clock.code(secret)})
    with client.application.app_context():
        assert get_user().two_factor_enabled is False
    assert is_logged_in(client)
