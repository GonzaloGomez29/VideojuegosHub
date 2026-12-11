import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from flask import abort, current_app, g, request, session
from flask_login import login_user
from flask_login.config import COOKIE_DURATION, COOKIE_NAME
from flask_login.utils import decode_cookie

from app.features.auth.models import ActiveSession, User
from app.features.auth.repositories import ActiveSessionRepository, UserRepository

ACTIVITY_INTERVAL = timedelta(minutes=5)


def _utcnow() -> datetime:
    # MariaDB DATETIME stores UTC without an offset.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def describe_user_agent(user_agent: str) -> tuple[str, str]:
    agent = user_agent.lower()
    browser = next(
        (
            name
            for marker, name in (
                ("edg", "Edge"),
                ("opr/", "Opera"),
                ("firefox/", "Firefox"),
                ("fxios/", "Firefox"),
                ("samsungbrowser/", "Samsung Internet"),
                ("chrome/", "Chrome"),
                ("crios/", "Chrome"),
                ("safari/", "Safari"),
            )
            if marker in agent
        ),
        "Unknown browser",
    )
    device = next(
        (
            name
            for marker, name in (
                ("iphone", "iPhone"),
                ("ipad", "iPad"),
                ("android", "Android"),
                ("windows", "Windows"),
                ("cros", "ChromeOS"),
                ("macintosh", "macOS"),
                ("linux", "Linux"),
            )
            if marker in agent
        ),
        "Unknown device",
    )
    return browser, device


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class ActiveSessionService:
    def __init__(self):
        self.repository = ActiveSessionRepository()
        self.users = UserRepository()

    def start(self, user: User, remember: bool) -> None:
        now = _utcnow()
        duration = current_app.permanent_session_lifetime
        if remember:
            duration = current_app.config.get("REMEMBER_COOKIE_DURATION", COOKIE_DURATION)
            if isinstance(duration, int):
                duration = timedelta(seconds=duration)

        browser, device = describe_user_agent(request.user_agent.string)
        token = secrets.token_urlsafe(32)
        self.repository.remove_inactive(user, now)
        self.repository.session.add(
            ActiveSession(
                id=uuid4().hex,
                user_id=user.id,
                session_version=user.session_version,
                token_hash=_token_hash(token),
                device=device,
                browser=browser,
                # Other containers can reach Flask directly, and no trusted proxy is configured.
                ip_address=request.remote_addr,
                created_at=now,
                last_seen_at=now,
                expires_at=now + duration,
            )
        )
        self.repository.session.commit()
        g.login_token = token
        self._issue_cookie(user, remember)

    def load_user(self, login_id: str) -> User | None:
        try:
            user_id, version, token = login_id.split(":")
            user_id, version = int(user_id), int(version)
        except ValueError:
            return None
        if len(token) != 43:
            return None

        now = _utcnow()
        result = self.repository.resolve(user_id, version, _token_hash(token), now)
        if result is None:
            return None
        record, user = result
        g.active_session_id = record.id
        g.active_session_version = version
        g.login_token = token
        g.login_identifier = login_id
        cutoff = now - ACTIVITY_INTERVAL
        if record.last_seen_at <= cutoff:
            self.repository.touch(record, now, cutoff)
        return user

    def list_for(self, user: User) -> list[ActiveSession]:
        return self.repository.active_for(user, _utcnow()).order_by(ActiveSession.last_seen_at.desc()).all()

    def close_other(self, user: User, session_id: str) -> bool:
        deleted = (
            self.repository.active_for(user, _utcnow())
            .filter(ActiveSession.id == session_id, ActiveSession.id != g.active_session_id)
            .delete(synchronize_session=False)
        )
        self.repository.session.commit()
        return bool(deleted)

    def close_others(self, user: User) -> None:
        self.repository.active_for(user, _utcnow()).filter(ActiveSession.id != g.active_session_id).delete(
            synchronize_session=False
        )
        self.repository.session.commit()

    def close_current(self, user: User) -> None:
        ActiveSession.query.filter_by(id=g.active_session_id, user_id=user.id).delete(synchronize_session=False)
        self.repository.session.commit()

    def lock_current(self, user_id: int) -> tuple[User, ActiveSession]:
        # Serialize changes to credentials with password and second-factor logins.
        # End the read-only authentication snapshot before locking and rechecking the session.
        self.repository.session.rollback()
        user = self.users.lock_by_id(user_id)
        if user is None or user.session_version != g.active_session_version:
            abort(401)
        record = (
            self.repository.active_for(user, _utcnow())
            .filter_by(id=g.active_session_id)
            .populate_existing()
            .with_for_update()
            .one_or_none()
        )
        if record is None:
            abort(401)
        return user, record

    def commit_security_change(self, user: User, record: ActiveSession) -> None:
        cookie = request.cookies.get(current_app.config.get("REMEMBER_COOKIE_NAME", COOKIE_NAME))
        remember = bool(cookie and decode_cookie(cookie) == g.login_identifier)
        record.session_version = user.session_version
        ActiveSession.query.filter(ActiveSession.user_id == user.id, ActiveSession.id != record.id).delete(
            synchronize_session=False
        )
        self.repository.session.commit()
        self._issue_cookie(user, remember)

    @staticmethod
    def _issue_cookie(user: User, remember: bool) -> None:
        if not remember and current_app.config.get("REMEMBER_COOKIE_NAME", COOKIE_NAME) in request.cookies:
            session["_remember"] = "clear"  # Consumed by Flask-Login's cookie handler.
        login_user(user, remember=remember)
