from flask import Flask
from flask_login import LoginManager
from splent_framework.assets.asset_registry import register_asset
from splent_framework.blueprints.base_blueprint import BaseBlueprint
from splent_framework.db import db

auth_bp = BaseBlueprint("auth", __name__, template_folder="templates")


def init_feature(app: Flask) -> None:
    """Configure Flask-Login when the auth feature is registered.

    Lives here (not in app/__init__.py) so the central app factory stays
    feature-agnostic — login is an auth concern, not a product concern.
    """
    register_asset("js", "auth.assets", subfolder="js", filename="scripts.js")

    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"

    @login_manager.user_loader
    def load_user(user_id):
        """Resolve the id stored in the session or the "remember me" cookie.

        ``User.get_id`` returns ``"<id>:<session_version>"``. A session or a
        cookie issued before the version was bumped (2FA enabled or disabled)
        no longer matches and is treated as anonymous. Ids without a version
        come from sessions opened before the column existed: version 0.
        """
        from app.features.auth.models import User

        raw_id, _, raw_version = str(user_id).partition(":")
        try:
            uid = int(raw_id)
            version = int(raw_version) if raw_version else 0
        except ValueError:
            return None
        user = db.session.get(User, uid)
        if user is None or (user.session_version or 0) != version:
            return None
        return user
