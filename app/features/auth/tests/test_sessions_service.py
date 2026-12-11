from datetime import datetime, timedelta

import pytest

from app.features.auth import sessions
from app.features.auth.models import ActiveSession
from app.features.auth.repositories import UserRepository
from app.features.auth.sessions import ActiveSessionService

pytestmark = pytest.mark.service


@pytest.mark.parametrize("remember, days", [(False, 31), (True, 365)])
def test_session_uses_the_configured_cookie_lifetime(test_client, monkeypatch, remember, days):
    now = datetime(2026, 12, 11, 12)
    monkeypatch.setattr(sessions, "_utcnow", lambda: now)
    app = test_client.application
    monkeypatch.setitem(app.config, "PERMANENT_SESSION_LIFETIME", timedelta(days=31))
    monkeypatch.setitem(app.config, "REMEMBER_COOKIE_DURATION", timedelta(days=365))
    with app.test_request_context("/login"):
        user = UserRepository().create(email="service@example.com", password="service-password")
        ActiveSessionService().start(user, remember=remember)
        stored = ActiveSession.query.one()
        assert stored.created_at == stored.last_seen_at == now
        assert stored.expires_at == now + timedelta(days=days)
