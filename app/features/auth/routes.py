import time

from flask import abort, current_app, flash, g, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, logout_user
from flask_wtf import FlaskForm
from splent_framework.utils.form_helpers import form_error

from app import db
from app.features.auth import auth_bp
from app.features.auth.forms import ChangePasswordForm, LoginForm, SignupForm, TwoFactorCodeForm
from app.features.auth.models import User
from app.features.auth.services import AuthenticationService
from app.features.auth.sessions import ActiveSessionService
from app.features.auth.two_factor import TwoFactorService
from app.features.profile.services import UserProfileService

authentication_service = AuthenticationService()
user_profile_service = UserProfileService()
two_factor_service = TwoFactorService()
active_session_service = ActiveSessionService()

#: Session key holding a login that passed the password and awaits the code.
PENDING_LOGIN_KEY = "two_factor_pending_login"
#: Session key holding the secret being set up, until a first code confirms it.
SETUP_SECRET_KEY = "two_factor_setup_secret"
PENDING_LOGIN_TTL_SECONDS = 300
PENDING_LOGIN_MAX_ATTEMPTS = 5


@auth_bp.route("/signup/", methods=["GET", "POST"])
def show_signup_form():
    if current_user.is_authenticated:
        return redirect(url_for("public.index"))

    form = SignupForm()
    if form.validate_on_submit():
        email = form.email.data
        if not authentication_service.is_email_available(email):
            return form_error("auth/signup_form.html", form, {"email": [f"{email} in use"]})

        user = authentication_service.create_with_profile(commit=False, **form.data)
        active_session_service.start(user, remember=True)
        return redirect(url_for("public.index"))

    return render_template("auth/signup_form.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("public.index"))

    form = LoginForm()
    if request.method == "POST" and form.validate_on_submit():
        # A stale cookie may have opened a read-only transaction before password verification.
        db.session.rollback()
        user = authentication_service.authenticate(form.email.data, form.password.data, lock=True)
        if user is None:
            return form_error("auth/login_form.html", form, {"credentials": ["Invalid credentials"]})

        remember = bool(form.remember_me.data)
        if user.two_factor_enabled:
            # The password was right, but no session is opened (and no
            # "remember me" cookie is set) until the second factor is checked.
            session[PENDING_LOGIN_KEY] = {
                "user_id": user.id,
                "version": user.session_version,
                "remember": remember,
                "started": int(time.time()),
                "attempts": 0,
            }
            return redirect(url_for("auth.login_two_factor"))

        session.pop(PENDING_LOGIN_KEY, None)
        active_session_service.start(user, remember=remember)
        return redirect(url_for("public.index"))

    return render_template("auth/login_form.html", form=form)


@auth_bp.route("/login/two-factor", methods=["GET", "POST"])
def login_two_factor():
    if current_user.is_authenticated:
        return redirect(url_for("public.index"))

    pending = session.get(PENDING_LOGIN_KEY)
    user = _pending_login_user(pending)
    if user is None:
        session.pop(PENDING_LOGIN_KEY, None)
        flash("Your login session expired. Please log in again.", "error")
        return redirect(url_for("auth.login"))

    form = TwoFactorCodeForm()
    if request.method == "POST" and form.validate_on_submit():
        if two_factor_service.verify(user, form.code.data, commit=False):
            session.pop(PENDING_LOGIN_KEY, None)
            active_session_service.start(user, remember=bool(pending.get("remember")))
            return redirect(url_for("public.index"))

        pending["attempts"] = int(pending.get("attempts", 0)) + 1
        if pending["attempts"] >= PENDING_LOGIN_MAX_ATTEMPTS:
            session.pop(PENDING_LOGIN_KEY, None)
            flash("Too many invalid codes. Please log in again.", "error")
            return redirect(url_for("auth.login"))
        session[PENDING_LOGIN_KEY] = pending
        return render_template("auth/two_factor_login.html", form=form, error="Invalid authentication code"), 200

    return render_template("auth/two_factor_login.html", form=form)


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    form = FlaskForm()
    if request.method in ("GET", "HEAD"):
        if not current_user.is_authenticated and PENDING_LOGIN_KEY not in session:
            return redirect(url_for("public.index"))
        return _no_store(render_template("auth/logout.html", form=form))

    if not form.validate_on_submit():
        abort(400)
    if current_user.is_authenticated:
        active_session_service.close_current(current_user)
    logout_user()
    session.pop(PENDING_LOGIN_KEY, None)
    session.pop(SETUP_SECRET_KEY, None)
    return redirect(url_for("public.index"))


@auth_bp.get("/profile/sessions")
@login_required
def active_sessions():
    return _no_store(
        render_template(
            "auth/active_sessions.html",
            sessions=active_session_service.list_for(current_user),
            current_session_id=g.active_session_id,
            form=FlaskForm(),
        )
    )


@auth_bp.post("/profile/sessions/<string(length=32):session_id>/close")
@login_required
def close_session(session_id):
    if not FlaskForm().validate_on_submit():
        abort(400)
    if session_id == g.active_session_id:
        flash("Use Logout to close your current session.", "error")
    elif not active_session_service.close_other(current_user, session_id):
        flash("That session is no longer available.", "error")
    else:
        flash("Session closed.", "success")
    return redirect(url_for("auth.active_sessions"))


@auth_bp.post("/profile/sessions/close-others")
@login_required
def close_other_sessions():
    if not FlaskForm().validate_on_submit():
        abort(400)
    active_session_service.close_others(current_user)
    flash("All other sessions were closed.", "success")
    return redirect(url_for("auth.active_sessions"))


@auth_bp.route("/profile/password", methods=["GET", "POST"])
@login_required
def change_password():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        user, record = active_session_service.lock_current(current_user.id)
        if user.check_password(form.current_password.data):
            user.set_password(form.new_password.data)
            user.session_version += 1
            active_session_service.commit_security_change(user, record)
            session.pop(SETUP_SECRET_KEY, None)
            session.pop(PENDING_LOGIN_KEY, None)
            flash("Password changed. All other sessions were closed.", "success")
            return redirect(url_for("auth.active_sessions"))
        form.current_password.errors.append("Incorrect current password.")
    return _no_store(render_template("auth/change_password.html", form=form))


# --------------------------------------------------------------------------
# Two-factor authentication settings (reached from the user profile)
# --------------------------------------------------------------------------


@auth_bp.route("/profile/two-factor", methods=["GET"])
@login_required
def two_factor_settings():
    user = current_user._get_current_object()
    return _no_store(
        render_template(
            "auth/two_factor_settings.html",
            user=user,
            form=TwoFactorCodeForm(),
        )
    )


@auth_bp.route("/profile/two-factor/setup", methods=["GET", "POST"])
@login_required
def two_factor_setup():
    user = current_user._get_current_object()
    if user.two_factor_enabled:
        return redirect(url_for("auth.two_factor_settings"))

    secret = session.get(SETUP_SECRET_KEY)
    if not secret:
        secret = two_factor_service.generate_secret()
        session[SETUP_SECRET_KEY] = secret

    form = TwoFactorCodeForm()
    error = None
    if request.method == "POST" and form.validate_on_submit():
        user, record = active_session_service.lock_current(user.id)
        if user.two_factor_enabled:
            return redirect(url_for("auth.two_factor_settings"))
        codes = two_factor_service.enable(user, secret, form.code.data, commit=False)
        if codes is not None:
            session.pop(SETUP_SECRET_KEY, None)
            active_session_service.commit_security_change(user, record)
            return _no_store(render_template("auth/two_factor_recovery_codes.html", codes=codes))
        error = "Invalid code. Check that your phone's clock is correct and try again."

    uri = two_factor_service.provisioning_uri(user, secret)
    return _no_store(
        render_template(
            "auth/two_factor_setup.html",
            form=form,
            secret=secret,
            qr_code=two_factor_service.qr_code_data_uri(uri),
            error=error,
        )
    )


@auth_bp.route("/profile/two-factor/disable", methods=["POST"])
@login_required
def two_factor_disable():
    form = TwoFactorCodeForm()
    if form.validate_on_submit():
        user, record = active_session_service.lock_current(current_user.id)
        if two_factor_service.disable(user, form.code.data, commit=False):
            active_session_service.commit_security_change(user, record)
            flash("Two-factor authentication disabled.", "success")
            return redirect(url_for("auth.two_factor_settings"))
    flash("Invalid code: two-factor authentication is still enabled.", "error")
    return redirect(url_for("auth.two_factor_settings"))


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def _pending_login_user(pending) -> User | None:
    if not isinstance(pending, dict):
        return None
    if int(time.time()) - int(pending.get("started", 0)) > PENDING_LOGIN_TTL_SECONDS:
        return None
    user_id = pending.get("user_id")
    if request.method == "POST":
        db.session.rollback()
        user = active_session_service.users.lock_by_id(user_id)
    else:
        user = db.session.get(User, user_id)
    if user is None or not user.two_factor_enabled or pending.get("version") != user.session_version:
        return None
    return user


def _no_store(body):
    """Pages showing a TOTP secret or recovery codes must not be cached."""
    response = current_app.make_response(body)
    response.headers["Cache-Control"] = "no-store"
    return response
