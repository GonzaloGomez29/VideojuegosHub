"""Two-factor authentication for the application."""

import base64
import io
import os
import secrets
import time
from datetime import datetime, timezone

import pyotp
import qrcode
import qrcode.image.svg
from werkzeug.security import check_password_hash, generate_password_hash

from app import db
from app.features.auth.models import RecoveryCode, User
from app.features.auth.repositories import RecoveryCodeRepository

RECOVERY_CODE_COUNT = 10
RECOVERY_CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
RECOVERY_CODE_LENGTH = 10


def _now() -> float:
    """Current Unix time. A seam so tests can move the clock."""
    return time.time()


def normalize_code(code: str | None) -> str:
    """Drop the spaces and dashes people type or paste along with a code."""
    return "".join((code or "").split()).replace("-", "").lower()


class TwoFactorService:
    def __init__(self):
        self.recovery_codes = RecoveryCodeRepository()

    @staticmethod
    def generate_secret() -> str:
        return pyotp.random_base32()

    @staticmethod
    def provisioning_uri(user: User, secret: str) -> str:
        return pyotp.TOTP(secret).provisioning_uri(
            name=user.email, issuer_name=os.getenv("FLASK_APP_NAME") or "VideojuegosHub"
        )

    @staticmethod
    def qr_code_data_uri(uri: str) -> str:
        """Render *uri* as an SVG QR code"""
        image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
        buffer = io.BytesIO()
        image.save(buffer)
        return "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")

    def enable(self, user: User, secret: str, code: str, *, commit: bool = True) -> list[str] | None:
        """Turn 2FA on if *code* is valid for *secret*.

        Returns the new recovery codes in plain text (the only time they are
        available), or ``None`` when the code is wrong.
        """
        if not self._totp_is_valid(secret, code):
            return None
        user.totp_secret = secret
        user.two_factor_enabled = True
        user.session_version = (user.session_version or 0) + 1
        codes = self._replace_recovery_codes(user)
        if commit:
            db.session.commit()
        return codes

    def disable(self, user: User, code: str, *, commit: bool = True) -> bool:
        """Turn 2FA off, if *code* is a current TOTP code or an unused recovery code."""
        if not user.two_factor_enabled or not self.verify(user, code, commit=False):
            db.session.rollback()
            return False
        user.two_factor_enabled = False
        user.totp_secret = None
        user.session_version = (user.session_version or 0) + 1
        self.recovery_codes.delete_for_user(user.id)
        if commit:
            db.session.commit()
        return True

    # --------------------------------------------------------- verifying --

    def verify(self, user: User, code: str, commit: bool = True) -> bool:
        """Accept either a TOTP code or a recovery code (which is then spent)."""
        return self.verify_totp(user, code) or self.use_recovery_code(user, code, commit=commit)

    def verify_totp(self, user: User, code: str) -> bool:
        return user.two_factor_enabled and bool(user.totp_secret) and self._totp_is_valid(user.totp_secret, code)

    def use_recovery_code(self, user: User, code: str, commit: bool = True) -> bool:
        candidate = normalize_code(code)
        if not user.two_factor_enabled or len(candidate) != RECOVERY_CODE_LENGTH:
            return False
        for stored in self.recovery_codes.unused_for_user(user.id):
            if check_password_hash(stored.code_hash, candidate):
                stored.used_at = datetime.now(timezone.utc)
                if commit:
                    db.session.commit()
                return True
        return False

    # ----------------------------------------------------------- helpers --

    @staticmethod
    def _totp_is_valid(secret: str, code: str) -> bool:
        """Accept the current code and the ones 30 s before and after (clock drift)."""
        candidate = normalize_code(code)
        if len(candidate) != 6 or not candidate.isdigit():
            return False
        return pyotp.TOTP(secret).verify(candidate, for_time=int(_now()), valid_window=1)

    def _replace_recovery_codes(self, user: User) -> list[str]:
        self.recovery_codes.delete_for_user(user.id)
        codes = [
            "".join(secrets.choice(RECOVERY_CODE_ALPHABET) for _ in range(RECOVERY_CODE_LENGTH))
            for _ in range(RECOVERY_CODE_COUNT)
        ]
        for plain in codes:
            db.session.add(RecoveryCode(user_id=user.id, code_hash=generate_password_hash(plain)))
        return [f"{c[:5]}-{c[5:]}" for c in codes]
