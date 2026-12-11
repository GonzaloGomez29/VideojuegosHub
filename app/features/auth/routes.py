import time

from flask import current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from splent_framework.utils.form_helpers import form_error

from app import db
from app.features.auth import auth_bp
from app.features.auth.forms import LoginForm, SignupForm, TwoFactorCodeForm
from app.features.auth.models import User
from app.features.auth.services import AuthenticationService
from app.features.auth.two_factor import TwoFactorService
from app.features.profile.services import UserProfileService

authentication_service = AuthenticationService()
user_profile_service = UserProfileService()
two_factor_service = TwoFactorService()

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

        user = authentication_service.create_with_profile(**form.data)
        login_user(user, remember=True)
        return redirect(url_for("public.index"))

    return render_template("auth/signup_form.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("public.index"))

    form = LoginForm()
    if request.method == "POST" and form.validate_on_submit():
        user = authentication_service.authenticate(form.email.data, form.password.data)
        if user is None:
            return form_error("auth/login_form.html", form, {"credentials": ["Invalid credentials"]})

        remember = bool(form.remember_me.data)
        if user.two_factor_enabled:
            # The password was right, but no session is opened (and no
            # "remember me" cookie is set) until the second factor is checked.
            session[PENDING_LOGIN_KEY] = {
                "user_id": user.id,
                "remember": remember,
                "started": int(time.time()),
                "attempts": 0,
            }
            return redirect(url_for("auth.login_two_factor"))

        login_user(user, remember=remember)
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
        if two_factor_service.verify(user, form.code.data):
            session.pop(PENDING_LOGIN_KEY, None)
            login_user(user, remember=bool(pending.get("remember")))
            return redirect(url_for("public.index"))

        pending["attempts"] = int(pending.get("attempts", 0)) + 1
        if pending["attempts"] >= PENDING_LOGIN_MAX_ATTEMPTS:
            session.pop(PENDING_LOGIN_KEY, None)
            flash("Too many invalid codes. Please log in again.", "error")
            return redirect(url_for("auth.login"))
        session[PENDING_LOGIN_KEY] = pending
        return render_template("auth/two_factor_login.html", form=form, error="Invalid authentication code"), 200

    return render_template("auth/two_factor_login.html", form=form)


@auth_bp.route("/logout")
def logout():
    logout_user()
    session.pop(PENDING_LOGIN_KEY, None)
    session.pop(SETUP_SECRET_KEY, None)
    return redirect(url_for("public.index"))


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
        codes = two_factor_service.enable(user, secret, form.code.data)
        if codes is not None:
            session.pop(SETUP_SECRET_KEY, None)
            _refresh_login(user)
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
    user = current_user._get_current_object()
    form = TwoFactorCodeForm()
    if form.validate_on_submit() and two_factor_service.disable(user, form.code.data):
        _refresh_login(user)
        flash("Two-factor authentication disabled.", "success")
    else:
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
    user = db.session.get(User, pending.get("user_id"))
    if user is None or not user.two_factor_enabled:
        return None
    return user


def _refresh_login(user: User) -> None:
    """Keep this session open after ``session_version`` changed.

    Every other session and "remember me" cookie of the user stops working;
    this one is reissued, with a new cookie if it had one.
    """
    cookie_name = current_app.config.get("REMEMBER_COOKIE_NAME", "remember_token")
    login_user(user, remember=cookie_name in request.cookies)


def _no_store(body):
    """Pages showing a TOTP secret or recovery codes must not be cached."""
    response = current_app.make_response(body)
    response.headers["Cache-Control"] = "no-store"
    return response
