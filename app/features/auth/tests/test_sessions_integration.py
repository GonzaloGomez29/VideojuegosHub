from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier, Event

import pytest
from bs4 import BeautifulSoup

from app.features.auth import sessions
from app.features.auth.models import ActiveSession, User
from app.features.auth.routes import PENDING_LOGIN_KEY, SETUP_SECRET_KEY
from app.features.auth.services import AuthenticationService
from app.features.auth.sessions import ActiveSessionService
from app.features.auth.two_factor import TwoFactorService

pytestmark = pytest.mark.integration

EMAIL = "sessions@example.com"
PASSWORD = "starting-password"
NEW_PASSWORD = "changed-password"
PROFILE = "/profile/summary"
SESSIONS = "/profile/sessions"
PASSWORD_PAGE = "/profile/password"
OTHER_AGENT = "Mozilla/5.0 (Android 15) Chrome/132.0 Mobile Safari/537.36"


@pytest.fixture
def owner(test_client):
    # Use the fixture's clean database without keeping the first client's context open.
    client = test_client.application.test_client()
    signup(client)
    return client


def signup(client, email=EMAIL):
    assert (
        client.post(
            "/signup/", data={"email": email, "password": PASSWORD, "name": "Session", "surname": "Tester"}
        ).status_code
        == 302
    )


def login(client, password=PASSWORD, **kwargs):
    return client.post("/login", data={"email": EMAIL, "password": password, "remember_me": "y"}, **kwargs)


def list_rows(client):
    response = client.get(SESSIONS)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    return BeautifulSoup(response.text, "html.parser").select("tbody tr")


def assert_protected(client):
    blocked = client.get(PROFILE)
    assert blocked.status_code == 302
    assert "/login" in blocked.headers["Location"]


def capture_auth_cookies(client):
    cookies = {}
    for name in ("session", "remember_token"):
        cookie = client.get_cookie(name)
        assert cookie is not None, f"Missing {name} cookie before revocation"
        cookies[name] = cookie.value
    return cookies


def cookie_only_clients(app, originals):
    for name, value in originals.items():
        client = app.test_client()
        client.set_cookie(name, value)
        yield name, client


def assert_session_and_remember_revoked(app, originals):
    for name, client in cookie_only_clients(app, originals):
        response = client.get(PROFILE)
        assert response.status_code == 302, f"{name} alone still grants access"
        assert "/login" in response.headers["Location"]


def enable_two_factor(client, clock):
    assert client.get("/profile/two-factor/setup").status_code == 200
    with client.session_transaction() as browser_session:
        secret = browser_session[SETUP_SECRET_KEY]
    response = client.post("/profile/two-factor/setup", data={"code": clock.code(secret)})
    assert b"recovery-codes" in response.data
    return secret


def test_concurrent_signups_open_independent_sessions(test_client):
    app = test_client.application
    gate = Barrier(8, timeout=10)

    def register(index):
        client = app.test_client()
        gate.wait()
        signup(client, email=f"sessions-{index}@example.com")
        assert client.get(PROFILE).status_code == 200

    with ThreadPoolExecutor(max_workers=gate.parties) as workers:
        list(workers.map(register, range(gate.parties)))
    with app.app_context():
        assert len({record.user_id for record in ActiveSession.query.all()}) == gate.parties


def test_independent_logins_list_metadata_and_remember_restores_the_same_session(owner):
    other = owner.application.test_client()
    assert (
        login(
            other,
            headers={
                "User-Agent": OTHER_AGENT,
                "X-Forwarded-For": "198.51.100.22",
                "X-Real-IP": "198.51.100.23",
                "Forwarded": "for=198.51.100.24",
            },
            environ_overrides={"REMOTE_ADDR": "192.0.2.10"},
        ).status_code
        == 302
    )

    rows = list_rows(owner)
    assert len(rows) == 2
    assert sum("Current session" in row.text for row in rows) == 1
    other_row = next(row for row in rows if row.find("form"))
    for value in ("Android", "Chrome", "192.0.2.10"):
        assert value in other_row.text
    assert "198.51.100." not in other_row.text
    assert len(other_row.select("td")) == 6
    assert other_row.select("td")[3].text.strip() == other_row.select("td")[4].text.strip()

    with other.session_transaction() as browser_session:
        token = browser_session["_user_id"].rsplit(":", 1)[1]
    assert token not in owner.get(SESSIONS).text
    other.delete_cookie("session")
    assert other.get(PROFILE).status_code == 200
    restored_rows = list_rows(other)
    assert len(restored_rows) == 2
    assert "Current session" in next(row for row in restored_rows if "Android" in row.text).text
    with owner.application.app_context():
        records = ActiveSession.query.all()
        assert len(records) == 2
        assert len({record.token_hash for record in records}) == 2
        assert all(record.token_hash != token and record.id != token for record in records)


def test_activity_is_throttled_and_an_expired_session_cannot_return(test_client, monkeypatch):
    now = datetime(2026, 12, 11, 12)
    monkeypatch.setattr(sessions, "_utcnow", lambda: now)
    app = test_client.application
    browser = app.test_client()
    signup(browser)
    now += timedelta(minutes=4)
    assert browser.get(PROFILE).status_code == 200
    with app.app_context():
        stored = ActiveSession.query.one()
        assert stored.last_seen_at == stored.created_at
        expires_at = stored.expires_at

    now += timedelta(minutes=1)
    assert browser.get(PROFILE).status_code == 200
    with app.app_context():
        assert ActiveSession.query.one().last_seen_at == now

    cookies = capture_auth_cookies(browser)
    now = expires_at
    assert_session_and_remember_revoked(app, cookies)
    assert login(browser).status_code == 302
    with app.app_context():
        assert ActiveSession.query.one().created_at == now


def test_close_one_then_close_all_other_sessions(owner):
    app = owner.application
    other = app.test_client()
    third = app.test_client()
    assert login(other, headers={"User-Agent": OTHER_AGENT}).status_code == 302
    assert login(third).status_code == 302
    target = next(row for row in list_rows(owner) if "Android" in row.text).form["action"]
    other_cookies = capture_auth_cookies(other)
    third_cookies = capture_auth_cookies(third)
    for name, client in cookie_only_clients(app, other_cookies):
        assert client.get(PROFILE).status_code == 200, f"{name} should grant access before revocation"

    closed = owner.post(target, follow_redirects=True)
    assert b"Session closed." in closed.data
    assert_session_and_remember_revoked(app, other_cookies)
    assert_protected(other)
    assert owner.get(PROFILE).status_code == 200
    assert third.get(PROFILE).status_code == 200
    assert owner.post(f"{SESSIONS}/close-others").status_code == 302
    assert_session_and_remember_revoked(app, third_cookies)
    assert_protected(third)
    assert len(list_rows(owner)) == 1
    assert b"There are no other active sessions." in owner.get(SESSIONS).data


def test_logout_revokes_the_current_session_and_safe_methods_only_show_confirmation(owner, monkeypatch):
    app = owner.application
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", True)
    confirmation = owner.get("/logout")
    assert confirmation.status_code == 200
    assert owner.head("/logout").status_code == 200
    assert owner.get(PROFILE).status_code == 200
    cookies = capture_auth_cookies(owner)
    form = BeautifulSoup(confirmation.text, "html.parser").find("form", action="/logout")
    assert form["method"] == "post"
    csrf_token = form.find("input", {"name": "csrf_token"})["value"]

    assert owner.post("/logout", data={"csrf_token": csrf_token}).status_code == 302
    assert owner.get_cookie("remember_token") is None
    assert_session_and_remember_revoked(app, cookies)
    assert_protected(owner)


def test_owner_scope_and_csrf_protect_session_actions(owner, monkeypatch):
    app = owner.application
    foreign = app.test_client()
    signup(foreign, email="foreign@example.com")
    anonymous = app.test_client()
    other = app.test_client()
    login(other, headers={"User-Agent": OTHER_AGENT})
    target = next(row for row in list_rows(owner) if "Android" in row.text).form["action"]
    assert anonymous.get(SESSIONS).status_code == 302
    assert anonymous.post(target).status_code == 302
    assert foreign.get(target).status_code == 405
    assert b"That session is no longer available." in foreign.post(target, follow_redirects=True).data
    assert other.get(PROFILE).status_code == 200

    with app.app_context():
        user = User.query.filter_by(email=EMAIL).one()
        current = ActiveSession.query.filter_by(user_id=user.id, device="Unknown device").one().id
    current_close = owner.post(f"{SESSIONS}/{current}/close", follow_redirects=True)
    assert b"Use Logout to close your current session." in current_close.data
    assert owner.get(PROFILE).status_code == 200

    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", True)
    assert owner.post(target).status_code == 400
    assert owner.post(f"{SESSIONS}/close-others").status_code == 400
    assert owner.post("/logout").status_code == 400
    assert other.get(PROFILE).status_code == 200
    assert owner.get(PROFILE).status_code == 200
    form = next(row for row in list_rows(owner) if "Android" in row.text).form
    csrf_token = form.find("input", {"name": "csrf_token"})["value"]
    cookies = capture_auth_cookies(other)
    assert owner.post(target, data={"csrf_token": csrf_token}).status_code == 302
    assert_session_and_remember_revoked(app, cookies)


def test_can_cancel_pending_two_factor_from_the_form_with_csrf(owner, clock, monkeypatch):
    enable_two_factor(owner, clock)
    app = owner.application
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", True)
    browser = app.test_client()
    form = BeautifulSoup(browser.get("/login").text, "html.parser")
    csrf_token = form.find("input", {"name": "csrf_token"})["value"]
    password_step = browser.post("/login", data={"email": EMAIL, "password": PASSWORD, "csrf_token": csrf_token})
    assert password_step.headers["Location"] == "/login/two-factor"

    challenge = BeautifulSoup(browser.get("/login/two-factor").text, "html.parser")
    cancel = challenge.find("button", string=lambda text: text and "Cancel and go back" in text)
    assert cancel["formaction"] == "/logout"
    assert cancel.find_parent("form")["method"] == "post"
    assert browser.post(cancel["formaction"]).status_code == 400
    with browser.session_transaction() as browser_session:
        assert PENDING_LOGIN_KEY in browser_session

    csrf_token = challenge.find("input", {"name": "csrf_token"})["value"]
    assert browser.post(cancel["formaction"], data={"csrf_token": csrf_token}).status_code == 302
    with browser.session_transaction() as browser_session:
        assert PENDING_LOGIN_KEY not in browser_session
    assert browser.get("/login/two-factor").headers["Location"] == "/login"
    assert_protected(browser)
    assert len(list_rows(owner)) == 1


def test_concurrent_logins_use_the_password_and_session_version_at_commit(owner, monkeypatch):
    app = owner.application
    prior_login = app.test_client()
    old_password_logins = [app.test_client(), app.test_client()]
    new_password_login = app.test_client()
    # A rejected cookie exercises the read performed before the password takes the account lock.
    assert login(old_password_logins[0]).status_code == 302
    stale_session = capture_auth_cookies(old_password_logins[0])["session"]
    assert owner.post(f"{SESSIONS}/close-others").status_code == 302
    old_password_logins[0] = app.test_client()
    old_password_logins[0].set_cookie("session", stale_session)
    prior_verified, release_prior = Event(), Event()
    change_attempted, change_locked, release_change = Event(), Event(), Event()
    concurrent_logins = Barrier(4, timeout=15)

    start = ActiveSessionService.start
    lock_current = ActiveSessionService.lock_current
    commit_security_change = ActiveSessionService.commit_security_change
    authenticate = AuthenticationService.authenticate

    def pause_first_login(self, user, remember):
        if not prior_verified.is_set():
            prior_verified.set()
            assert release_prior.wait(15)
        return start(self, user, remember)

    def note_change_attempt(self, user_id):
        change_attempted.set()
        return lock_current(self, user_id)

    def pause_change(self, user, record):
        change_locked.set()
        assert release_change.wait(15)
        return commit_security_change(self, user, record)

    def synchronize_logins(self, email, password, **kwargs):
        if change_locked.is_set():
            concurrent_logins.wait()
        return authenticate(self, email, password, **kwargs)

    monkeypatch.setattr(ActiveSessionService, "start", pause_first_login)
    monkeypatch.setattr(ActiveSessionService, "lock_current", note_change_attempt)
    monkeypatch.setattr(ActiveSessionService, "commit_security_change", pause_change)
    monkeypatch.setattr(AuthenticationService, "authenticate", synchronize_logins)
    password_data = {"current_password": PASSWORD, "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}

    with ThreadPoolExecutor(max_workers=4) as executor:
        try:
            first = executor.submit(login, prior_login)
            assert prior_verified.wait(15)
            change = executor.submit(owner.post, PASSWORD_PAGE, data=password_data)
            assert change_attempted.wait(15)
            release_prior.set()
            assert first.result(timeout=15).status_code == 302
            old_cookies = capture_auth_cookies(prior_login)

            assert change_locked.wait(15)
            stale = [executor.submit(login, browser) for browser in old_password_logins]
            updated = executor.submit(login, new_password_login, NEW_PASSWORD)
            concurrent_logins.wait()
            release_change.set()
            assert change.result(timeout=15).headers["Location"] == SESSIONS
            for attempt in stale:
                assert b"Invalid credentials" in attempt.result(timeout=15).data
            assert updated.result(timeout=15).status_code == 302
        finally:
            release_prior.set()
            release_change.set()

    assert_session_and_remember_revoked(app, old_cookies)
    for browser in old_password_logins:
        assert browser.get_cookie("remember_token") is None
        assert_protected(browser)
    assert owner.get(PROFILE).status_code == 200
    assert new_password_login.get(PROFILE).status_code == 200
    with app.app_context():
        user = User.query.filter_by(email=EMAIL).one()
        records = ActiveSession.query.filter_by(user_id=user.id).all()
        assert len(records) == 2
        assert {record.session_version for record in records} == {user.session_version}


def test_password_change_keeps_current_login_and_two_factor_but_rejects_pending_and_other_logins(owner, clock):
    secret = enable_two_factor(owner, clock)
    pending = owner.application.test_client()
    other = owner.application.test_client()
    for client in (pending, other):
        assert login(client).headers["Location"].endswith("/login/two-factor")
    assert other.post("/login/two-factor", data={"code": clock.code(secret)}).status_code == 302
    assert other.get(PROFILE).status_code == 200

    with owner.application.app_context():
        account = User.query.filter_by(email=EMAIL).one()
        stored_codes = {code.code_hash for code in account.recovery_codes}

    data = {"current_password": PASSWORD, "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
    wrong = owner.post(PASSWORD_PAGE, data={**data, "current_password": "wrong"})
    assert b"Incorrect current password." in wrong.data
    mismatch = owner.post(PASSWORD_PAGE, data={**data, "confirm_password": "mismatch"})
    assert b"The passwords must match." in mismatch.data
    assert other.get(PROFILE).status_code == 200

    cookies = capture_auth_cookies(other)
    changed = owner.post(PASSWORD_PAGE, data=data, follow_redirects=True)
    assert b"Password changed." in changed.data
    assert_session_and_remember_revoked(owner.application, cookies)
    owner.delete_cookie("session")
    assert owner.get(PROFILE).status_code == 200
    assert pending.post("/login/two-factor", data={"code": clock.code(secret)}).headers["Location"] == "/login"
    assert_protected(pending)
    assert b"Invalid credentials" in login(pending).data
    assert login(pending, password=NEW_PASSWORD).headers["Location"].endswith("/login/two-factor")
    with owner.application.app_context():
        account = User.query.filter_by(email=EMAIL).one()
        assert account.two_factor_enabled and account.totp_secret == secret
        assert {code.code_hash for code in account.recovery_codes} == stored_codes


def test_two_factor_activation_and_deactivation_revoke_other_sessions(owner, clock):
    app = owner.application
    other = app.test_client()
    login(other)
    cookies = capture_auth_cookies(other)
    secret = enable_two_factor(owner, clock)
    assert_session_and_remember_revoked(app, cookies)
    assert len(list_rows(owner)) == 1

    pending = owner.application.test_client()
    assert login(pending).headers["Location"].endswith("/login/two-factor")
    assert_protected(pending)
    assert len(list_rows(owner)) == 1

    assert login(other).headers["Location"].endswith("/login/two-factor")
    assert other.post("/login/two-factor", data={"code": clock.code(secret)}).status_code == 302
    assert len(list_rows(owner)) == 2
    cookies = capture_auth_cookies(other)
    owner.post("/profile/two-factor/disable", data={"code": clock.code(secret)})
    assert_session_and_remember_revoked(app, cookies)
    assert len(list_rows(owner)) == 1

    next_secret = enable_two_factor(owner, clock)
    response = pending.post("/login/two-factor", data={"code": clock.code(next_secret)})
    assert response.headers["Location"] == "/login"
    assert_protected(pending)


def test_recovery_code_creates_a_session_and_legacy_login_ids_are_rejected(owner, clock):
    with owner.application.app_context():
        user = User.query.filter_by(email=EMAIL).one()
        service = TwoFactorService()
        secret = service.generate_secret()
        recovery_codes = service.enable(user, secret, clock.code(secret))
        legacy_id = user.get_id()
    old_browser = owner.application.test_client()
    with old_browser.session_transaction() as browser_session:
        browser_session["_user_id"] = legacy_id
    assert_protected(old_browser)

    assert login(old_browser).headers["Location"].endswith("/login/two-factor")
    assert old_browser.get_cookie("remember_token") is None
    assert old_browser.post("/login/two-factor", data={"code": recovery_codes[0]}).status_code == 302
    assert len(list_rows(old_browser)) == 1
    old_browser.delete_cookie("session")
    assert old_browser.get(PROFILE).status_code == 200
