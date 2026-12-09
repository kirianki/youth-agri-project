"""Credential issue / revoke / lockout (7.2). Youth tokens are hard-limited
to the youth API namespace — enforced in views, tested in test_api_scope."""
import re
import secrets
import uuid
from datetime import date, timedelta

import pyotp
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import check_password, make_password
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.utils import timezone

from .enums import CredentialStatus
from .models import RefreshTokenFamily, StaffUser, YouthCredential, YouthToken

_MFA_SIGNER_SALT = "mfa"
_MFA_CHALLENGE_MAX_AGE_SECONDS = 300  # 5 minutes


class AuthError(Exception):
    """Service-level auth failure, mapped to the standard error shape by views.

    ``code`` is the machine-readable error code, ``status`` the HTTP status
    (401 for bad credentials, 403 for locked/inactive/revoked accounts).
    """

    def __init__(self, code, message, status=401):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def issue_credential(*, username, pin, owner_type, youth=None, group=None, issued_by=None):
    return YouthCredential.objects.create(username=username, pin_hash=make_password(pin),
        owner_type=owner_type, youth=youth, group=group, issued_by=issued_by)


def revoke_credential(credential, *, by):
    credential.status = CredentialStatus.REVOKED
    credential.revoked_at = timezone.now(); credential.revoked_by = by
    credential.save(update_fields=["status", "revoked_at", "revoked_by", "updated_at"])
    return credential


# ---------------------------------------------------------------- staff login
def _staff_lockout():
    return (
        getattr(settings, "STAFF_LOCKOUT_ATTEMPTS", 5),
        getattr(settings, "STAFF_LOCKOUT_MINUTES", 15),
    )


def _record_staff_failure(user):
    attempts, minutes = _staff_lockout()
    user.failed_login_count = (user.failed_login_count or 0) + 1
    updates = ["failed_login_count"]
    if user.failed_login_count >= attempts:
        user.locked_until = timezone.now() + timedelta(minutes=minutes)
        updates.append("locked_until")
    user.save(update_fields=updates)


def authenticate_staff(email, password, ip=None):
    """Authenticate a staff user, enforcing lockout / active / employment.

    Lockout: 5 failed attempts lock the account for 15 minutes; a successful
    login resets the counter. Raises :class:`AuthError` with a clear code.
    """
    if not email or not password:
        raise AuthError("invalid_credentials", "Email and password are required.", status=401)
    user = StaffUser.objects.filter(email__iexact=email.strip()).first()
    if user is None:
        raise AuthError("invalid_credentials", "Invalid email or password.", status=401)
    now = timezone.now()
    if user.locked_until and user.locked_until > now:
        raise AuthError(
            "account_locked",
            f"Account is locked until {user.locked_until.isoformat()}. Try again later.",
            status=403,
        )
    if not user.is_active:
        raise AuthError("account_inactive", "This account is inactive.", status=403)
    if user.employment_end_date and user.employment_end_date < date.today():
        raise AuthError(
            "employment_ended",
            f"Employment ended on {user.employment_end_date.isoformat()}.",
            status=403,
        )
    authenticated = authenticate(email=user.email, password=password)
    if authenticated is None:
        _record_staff_failure(user)
        raise AuthError("invalid_credentials", "Invalid email or password.", status=401)
    if authenticated.failed_login_count or authenticated.locked_until:
        authenticated.failed_login_count = 0
        authenticated.locked_until = None
        authenticated.save(update_fields=["failed_login_count", "locked_until"])
    return authenticated


# ------------------------------------------------------------------ MFA (TOTP)
def issue_mfa_challenge(user):
    """Short-lived signed challenge token for the MFA verify step.

    Signed with ``django.core.signing.TimestampSigner`` (salt ``"mfa"``);
    the payload is just the staff user id — no secret, no code.
    """
    return TimestampSigner(salt=_MFA_SIGNER_SALT).sign(str(user.pk))


def enrol_totp(user):
    """Generate a fresh TOTP secret, store it, and enable 2FA for the user.

    Returns ``(secret, provisioning_uri)``. The secret is returned once so
    the user can enrol it in an authenticator app; it is stored on the user.
    """
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(
        name=user.email, issuer_name="Youth Agriculture")
    user.totp_secret = secret
    user.two_factor_enabled = True
    user.save(update_fields=["totp_secret", "two_factor_enabled"])
    return secret, uri


def verify_mfa_challenge(challenge_token, code):
    """Verify a signed MFA challenge + 6-digit TOTP code. Returns the user.

    The code is only accepted when the user actually has a TOTP secret
    enrolled; if no secret is set the error tells staff to enrol first.
    No code is ever accepted blindly.
    """
    if not challenge_token or not code:
        raise AuthError("invalid_mfa", "MFA token and code are required.", status=401)
    signer = TimestampSigner(salt=_MFA_SIGNER_SALT)
    try:
        user_pk = signer.unsign(challenge_token, max_age=_MFA_CHALLENGE_MAX_AGE_SECONDS)
    except SignatureExpired:
        raise AuthError("mfa_challenge_expired", "MFA challenge has expired. Log in again.", status=401)
    except BadSignature:
        raise AuthError("mfa_challenge_invalid", "Invalid MFA challenge.", status=401)
    try:
        user = StaffUser.objects.get(pk=user_pk)
    except (StaffUser.DoesNotExist, ValueError):
        raise AuthError("mfa_challenge_invalid", "Invalid MFA challenge.", status=401)
    if not getattr(user, "totp_secret", ""):
        raise AuthError(
            "totp_not_enrolled",
            "TOTP is not enrolled for this account. Enrol TOTP first (POST /api/v1/auth/mfa/enrol/).",
            status=400,
        )
    code = str(code).strip()
    if not re.fullmatch(r"\d{6}", code):
        raise AuthError("invalid_mfa_code", "MFA code must be 6 digits.", status=401)
    if not pyotp.TOTP(user.totp_secret).verify(code, valid_window=1):
        raise AuthError("invalid_mfa_code", "Invalid MFA code.", status=401)
    return user


# ------------------------------------------------------------- youth tokens
def _youth_lockout():
    return (
        getattr(settings, "YOUTH_LOCKOUT_ATTEMPTS", 5),
        getattr(settings, "YOUTH_LOCKOUT_MINUTES", 15),
    )


def issue_youth_token(credential, pin, device_uuid, device_label=None):
    """Verify a youth PIN and issue a 30-day device-bound YouthToken.

    Returns ``(token_obj, raw_token)`` — the raw token is shown exactly once
    and only its sha256 hash is stored. Lockout: 5 bad PINs lock the
    credential for 15 minutes; success resets the counter.
    Raises :class:`AuthError` for non-active/locked credentials and bad PINs.
    """
    if credential.status == CredentialStatus.REVOKED:
        raise AuthError("credential_revoked", "This credential has been revoked.", status=403)
    if credential.status == CredentialStatus.SUSPENDED:
        raise AuthError("credential_suspended", "This credential is suspended.", status=403)
    if credential.status != CredentialStatus.ACTIVE:
        raise AuthError("credential_not_active", "This credential is not active.", status=403)
    now = timezone.now()
    if credential.locked_until and credential.locked_until > now:
        raise AuthError(
            "credential_locked",
            f"Credential is locked until {credential.locked_until.isoformat()}.",
            status=403,
        )
    if not check_password(pin, credential.pin_hash):
        attempts, minutes = _youth_lockout()
        credential.failed_attempts = (credential.failed_attempts or 0) + 1
        updates = ["failed_attempts"]
        if credential.failed_attempts >= attempts:
            credential.locked_until = now + timedelta(minutes=minutes)
            updates.append("locked_until")
        credential.save(update_fields=updates)
        raise AuthError("invalid_pin", "Invalid PIN.", status=401)
    try:
        device_uuid = uuid.UUID(str(device_uuid))
    except (ValueError, AttributeError, TypeError):
        raise AuthError("invalid_device_uuid", "device_uuid must be a valid UUID.", status=400)
    credential.failed_attempts = 0
    credential.locked_until = None
    credential.last_used_at = now
    credential.save(update_fields=["failed_attempts", "locked_until", "last_used_at"])
    raw_token = f"{uuid.uuid4().hex}.{secrets.token_hex(16)}"  # 32 hex + 32 hex
    ttl_days = getattr(settings, "YOUTH_TOKEN_TTL_DAYS", 30)
    token = YouthToken.objects.create(
        credential=credential,
        token_hash=YouthToken.hash_token(raw_token),
        device_uuid=device_uuid,
        device_label=device_label or "",
        expires_at=now + timedelta(days=ttl_days),
        last_used_at=now,
    )
    return token, raw_token


def revoke_youth_token(token):
    """Revoke a YouthToken (instance, or raw token string). Returns the token."""
    if isinstance(token, str):
        token = YouthToken.objects.get(token_hash=YouthToken.hash_token(token))
    token.is_revoked = True
    token.save(update_fields=["is_revoked"])
    return token


# ------------------------------------------------------- refresh-token families
def record_refresh_family(*, owner_type, owner_id, family_id):
    """Record a refresh-token family (family_id = the refresh token's jti)."""
    family, _ = RefreshTokenFamily.objects.get_or_create(
        family_id=family_id,
        defaults={"owner_type": owner_type, "owner_id": str(owner_id)},
    )
    return family


def revoke_refresh_family(family_id):
    RefreshTokenFamily.objects.filter(family_id=family_id, revoked_at__isnull=True).update(
        revoked_at=timezone.now())


def revoke_all_refresh_families(owner_type, owner_id):
    """Revoke every refresh family for an owner (refresh-token reuse response)."""
    return RefreshTokenFamily.objects.filter(
        owner_type=owner_type, owner_id=str(owner_id), revoked_at__isnull=True
    ).update(revoked_at=timezone.now())


def revoke_refresh_token(raw_refresh):
    """Blacklist a refresh token and revoke its family. Best-effort: an
    already-invalid token is ignored (logout must still succeed)."""
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import RefreshToken

    try:
        unverified = RefreshToken(raw_refresh, verify=False)
        family_id = uuid.UUID(str(unverified["jti"]))
    except Exception:
        family_id = None
    if family_id is not None:
        revoke_refresh_family(family_id)
    try:
        RefreshToken(raw_refresh).blacklist()
    except Exception:
        pass


def rotate_staff_refresh(raw_refresh):
    """Rotate a staff refresh token, with reuse detection.

    Returns ``{"access": ..., "refresh": ...}`` (new pair). The old family
    is revoked and a new family recorded for the new token. If a revoked
    family is presented again (reuse), *all* families for that owner are
    revoked and the request fails — a stolen rotated refresh token cannot
    be replayed, and the theft invalidates every session for that owner.
    """
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import RefreshToken

    if not raw_refresh:
        raise AuthError("invalid_token", "Refresh token is required.", status=401)
    try:
        unverified = RefreshToken(raw_refresh, verify=False)
        family_id = uuid.UUID(str(unverified["jti"]))
        owner_id = str(unverified["user_id"])
    except Exception:
        raise AuthError("invalid_token", "Invalid refresh token.", status=401)
    family = RefreshTokenFamily.objects.filter(family_id=family_id).first()
    if family is not None and family.revoked_at is not None:
        # Reuse of a revoked/rotated refresh token: revoke everything.
        revoke_all_refresh_families("staff", owner_id)
        try:
            RefreshToken(raw_refresh).blacklist()
        except Exception:
            pass
        raise AuthError(
            "token_reuse_detected",
            "Refresh token reuse detected. All sessions have been revoked.",
            status=401,
        )
    try:
        old_refresh = RefreshToken(raw_refresh)
    except TokenError:
        raise AuthError("invalid_token", "Invalid or expired refresh token.", status=401)
    try:
        user = StaffUser.objects.get(pk=owner_id)
    except (StaffUser.DoesNotExist, ValueError):
        raise AuthError("invalid_token", "Invalid refresh token.", status=401)
    if not user.is_active:
        raise AuthError("account_inactive", "This account is inactive.", status=403)
    new_refresh = RefreshToken.for_user(user)
    record_refresh_family(
        owner_type="staff", owner_id=str(user.pk),
        family_id=uuid.UUID(str(new_refresh["jti"])))
    revoke_refresh_family(family_id)
    try:
        old_refresh.blacklist()
    except Exception:
        pass
    return {"access": str(new_refresh.access_token), "refresh": str(new_refresh)}
