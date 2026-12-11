from splent_framework.repositories.BaseRepository import BaseRepository

from app.features.auth.models import ActiveSession, RecoveryCode, User


class UserRepository(BaseRepository):
    def __init__(self):
        super().__init__(User)

    def create(self, commit: bool = True, **kwargs):
        password = kwargs.pop("password")
        instance = self.model(**kwargs)
        instance.set_password(password)
        self.session.add(instance)
        if commit:
            self.session.commit()
        else:
            self.session.flush()
        return instance

    def get_by_email(self, email: str, *, lock: bool = False):
        query = self.model.query.filter_by(email=email)
        if lock:
            query = query.populate_existing().with_for_update()
        return query.first()

    def lock_by_id(self, user_id: int) -> User | None:
        return self.session.get(User, user_id, populate_existing=True, with_for_update=True)


class RecoveryCodeRepository(BaseRepository):
    def __init__(self):
        super().__init__(RecoveryCode)

    def unused_for_user(self, user_id: int):
        return self.model.query.filter_by(user_id=user_id, used_at=None).all()

    def delete_for_user(self, user_id: int) -> None:
        self.model.query.filter_by(user_id=user_id).delete(synchronize_session=False)


class ActiveSessionRepository(BaseRepository):
    def __init__(self):
        super().__init__(ActiveSession)

    def active_for(self, user: User, now):
        return ActiveSession.query.filter(
            ActiveSession.user_id == user.id,
            ActiveSession.session_version == user.session_version,
            ActiveSession.expires_at > now,
        )

    def resolve(self, user_id, version, token_hash, now):
        return (
            self.session.query(ActiveSession, User)
            .join(User, ActiveSession.user_id == User.id)
            .filter(
                ActiveSession.token_hash == token_hash,
                ActiveSession.user_id == user_id,
                ActiveSession.session_version == version,
                ActiveSession.expires_at > now,
                User.session_version == version,
            )
            .one_or_none()
        )

    def remove_inactive(self, user: User, now) -> None:
        # A range delete before inserting a login can lock gaps around other users' sessions.
        inactive_ids = (
            ActiveSession.query.with_entities(ActiveSession.id)
            .filter(
                ActiveSession.user_id == user.id,
                (ActiveSession.expires_at <= now) | (ActiveSession.session_version != user.session_version),
            )
            .all()
        )
        if inactive_ids:
            ActiveSession.query.filter(ActiveSession.id.in_(session_id for (session_id,) in inactive_ids)).delete(
                synchronize_session=False
            )

    def touch(self, record, now, cutoff):
        ActiveSession.query.filter(
            ActiveSession.id == record.id,
            ActiveSession.session_version == record.session_version,
            ActiveSession.last_seen_at <= cutoff,
        ).update({ActiveSession.last_seen_at: now}, synchronize_session=False)
        self.session.commit()
