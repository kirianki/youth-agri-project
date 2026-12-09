"""Staff + youth authentication tests (7.1/7.2).

Covers staff login/JWT/session, lockout, MFA, refresh rotation + reuse
detection, youth PIN tokens, and youth-token namespace isolation.
"""
import hashlib
import re
import uuid
from datetime import date, timedelta

import pyotp
import pytest
from django.core.cache import caches
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.views import APIView

from apps.accounts.authentication import YouthTokenAuthentication
from apps.accounts.models import YouthToken
from apps.accounts.services import (
    issue_credential,
    issue_youth_token,
    revoke_credential,
    revoke_youth_token,
)
from tests.factories import make_group, make_project_region, make_user, make_youth

PASSWORD = "password123"


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    caches["throttle"].clear()
    yield
    caches["throttle"].clear()


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def staff():
    return make_user(email="staff@example.org", username="staff")


@pytest.fixture
def youth_cred():
    _, region = make_project_region()
    youth = make_youth(region)
    issuer = make_user(email="issuer@example.org", username="issuer")
    return issue_credential(
        username="youth-001", pin="1234", owner_type="individual",
        youth=youth, issued_by=issuer)


@pytest.fixture
def group_cred():
    _, region = make_project_region()
    group = make_group(region)
    return issue_credential(
        username="group-001", pin="5678", owner_type="group", group=group)


def _login(client, email="staff@example.org", password=PASSWORD):
    return client.post("/api/v1/auth/login/",
                       {"email": email, "password": password}, format="json")


def _youth_token(client, username, pin, device_uuid=None):
    return client.post("/api/v1/youth/auth/token/",
                       {"username": username, "pin": pin,
                        "device_uuid": str(device_uuid or uuid.uuid4())},
                       format="json")


def _issue_raw_token(cred, pin="1234"):
    token, raw = issue_youth_token(cred, pin, uuid.uuid4())
    return token, raw


# ---------------------------------------------------------------- staff login
@pytest.mark.django_db
def test_staff_login_success_session_and_jwt(client, staff):
    resp = _login(client)
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert data["access"] and data["refresh"]
    assert data["user"]["email"] == "staff@example.org"
    assert data["mfa_required"] is False
    assert resp.cookies.get("sessionid") is not None  # session login happened
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {data['access']}")
    me = client.get("/api/v1/auth/me/")
    assert me.status_code == 200
    assert me.json()["email"] == "staff@example.org"


@pytest.mark.django_db
def test_staff_login_wrong_password_increments(client, staff):
    resp = _login(client, password="wrongpassword")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "invalid_credentials"
    assert "request_id" in resp.json()["error"]
    staff.refresh_from_db()
    assert staff.failed_login_count == 1


@pytest.mark.django_db
def test_staff_lockout_after_5_failed_attempts(client, staff):
    for _ in range(5):
        assert _login(client, password="wrongpassword").status_code == 401
    staff.refresh_from_db()
    assert staff.failed_login_count == 5
    assert staff.locked_until is not None and staff.locked_until > timezone.now()
    # Correct password is still rejected while locked.
    resp = _login(client)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "account_locked"


@pytest.mark.django_db
def test_locked_user_rejected(client, staff):
    staff.locked_until = timezone.now() + timedelta(minutes=15)
    staff.save(update_fields=["locked_until"])
    resp = _login(client)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "account_locked"


@pytest.mark.django_db
def test_inactive_user_rejected(client, staff):
    staff.is_active = False
    staff.save(update_fields=["is_active"])
    resp = _login(client)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "account_inactive"


@pytest.mark.django_db
def test_ended_employment_rejected(client, staff):
    staff.employment_end_date = date.today() - timedelta(days=1)
    staff.save(update_fields=["employment_end_date"])
    resp = _login(client)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "employment_ended"


@pytest.mark.django_db
def test_successful_login_resets_failed_count(client, staff):
    _login(client, password="wrongpassword")
    assert _login(client).status_code == 200
    staff.refresh_from_db()
    assert staff.failed_login_count == 0
    assert staff.locked_until is None


# ------------------------------------------------------------- JWT refresh
@pytest.mark.django_db
def test_logout_revokes_refresh(client, staff):
    tokens = _login(client).json()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    resp = client.post("/api/v1/auth/logout/", {"refresh": tokens["refresh"]}, format="json")
    assert resp.status_code == 200
    resp = client.post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert resp.status_code == 401


@pytest.mark.django_db
def test_refresh_rotation_old_refresh_rejected_new_works(client, staff):
    tokens = _login(client).json()
    resp = client.post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert resp.status_code == 200, resp.content
    new = resp.json()
    assert new["access"] and new["refresh"] and new["refresh"] != tokens["refresh"]
    # New refresh rotates again fine (proves it works before any reuse).
    resp2 = client.post("/api/v1/auth/refresh/",
                        {"refresh": new["refresh"]}, format="json")
    assert resp2.status_code == 200, resp2.content
    # The original (already-rotated) refresh is now a reuse attempt: 401.
    assert client.post("/api/v1/auth/refresh/",
                       {"refresh": tokens["refresh"]}, format="json").status_code == 401


@pytest.mark.django_db
def test_refresh_reuse_detection_revokes_all_families(client, staff):
    tokens = _login(client).json()
    rotated = client.post("/api/v1/auth/refresh/",
                          {"refresh": tokens["refresh"]}, format="json").json()
    # Replaying the already-rotated refresh is reuse: 401 + all families revoked.
    resp = client.post("/api/v1/auth/refresh/",
                       {"refresh": tokens["refresh"]}, format="json")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "token_reuse_detected"
    # Even the legitimately rotated refresh now fails (all sessions revoked).
    assert client.post("/api/v1/auth/refresh/",
                       {"refresh": rotated["refresh"]}, format="json").status_code == 401


# ---------------------------------------------------------------------- MFA
@pytest.mark.django_db
def test_mfa_enrol_login_verify_flow(client, staff):
    client.force_authenticate(user=staff)
    enrol = client.post("/api/v1/auth/mfa/enrol/", {}, format="json")
    assert enrol.status_code == 200, enrol.content
    secret = enrol.json()["totp_secret"]
    assert enrol.json()["provisioning_uri"].startswith("otpauth://totp/")
    staff.refresh_from_db()
    assert staff.two_factor_enabled is True and staff.totp_secret == secret
    client.force_authenticate(user=None)
    resp = _login(client)
    assert resp.status_code == 200
    assert resp.json()["mfa_required"] is True
    assert resp.json()["mfa_methods"] == ["totp"]
    assert "access" not in resp.json()
    mfa_token = resp.json()["mfa_token"]
    # Wrong code rejected.
    bad = client.post("/api/v1/auth/mfa/verify/",
                      {"mfa_token": mfa_token, "code": "000000"}, format="json")
    assert bad.status_code == 401
    # Correct TOTP code issues full tokens.
    code = pyotp.TOTP(secret).now()
    good = client.post("/api/v1/auth/mfa/verify/",
                       {"mfa_token": mfa_token, "code": code}, format="json")
    assert good.status_code == 200, good.content
    assert good.json()["access"] and good.json()["refresh"]


@pytest.mark.django_db
def test_mfa_verify_without_enrolled_secret_errors(client, staff):
    staff.two_factor_enabled = True  # enabled, but no totp_secret enrolled
    staff.save(update_fields=["two_factor_enabled"])
    resp = _login(client)
    assert resp.json()["mfa_required"] is True
    verify = client.post("/api/v1/auth/mfa/verify/",
                         {"mfa_token": resp.json()["mfa_token"], "code": "123456"},
                         format="json")
    assert verify.status_code == 400
    assert verify.json()["error"]["code"] == "totp_not_enrolled"


# -------------------------------------------------------------- youth tokens
@pytest.mark.django_db
def test_youth_token_success_individual(client, youth_cred):
    device = uuid.uuid4()
    resp = _youth_token(client, "youth-001", "1234", device)
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert re.fullmatch(r"[0-9a-f]{32}\.[0-9a-f]{32}", data["token"])
    assert data["expires_at"]
    assert data["device_uuid"] == str(device)
    assert data["credential"]["username"] == "youth-001"
    assert data["credential"]["owner_type"] == "individual"
    assert data["credential"]["youth_id"] is not None
    assert data["credential"]["group_id"] is None
    # Only the hash is stored, never the raw token.
    stored = YouthToken.objects.get(credential=youth_cred)
    assert stored.token_hash == hashlib.sha256(data["token"].encode()).hexdigest()
    assert stored.token_hash != data["token"]


@pytest.mark.django_db
def test_youth_token_success_group(client, group_cred):
    resp = _youth_token(client, "group-001", "5678")
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert data["credential"]["owner_type"] == "group"
    assert data["credential"]["group_id"] is not None
    assert data["credential"]["youth_id"] is None


@pytest.mark.django_db
def test_youth_wrong_pin_lockout_after_5(client, youth_cred):
    for _ in range(5):
        resp = _youth_token(client, "youth-001", "9999")
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "invalid_pin"
    youth_cred.refresh_from_db()
    assert youth_cred.failed_attempts == 5
    assert youth_cred.locked_until is not None and youth_cred.locked_until > timezone.now()


@pytest.mark.django_db
def test_youth_revoked_credential_rejected(client, youth_cred):
    revoker = make_user(email="revoker@example.org", username="revoker")
    revoke_credential(youth_cred, by=revoker)
    resp = _youth_token(client, "youth-001", "1234")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "credential_revoked"


@pytest.mark.django_db
def test_youth_suspended_credential_rejected(client, youth_cred):
    youth_cred.status = "suspended"
    youth_cred.save(update_fields=["status"])
    resp = _youth_token(client, "youth-001", "1234")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "credential_suspended"


@pytest.mark.django_db
def test_youth_locked_credential_rejected(client, youth_cred):
    youth_cred.locked_until = timezone.now() + timedelta(minutes=15)
    youth_cred.save(update_fields=["locked_until"])
    resp = _youth_token(client, "youth-001", "1234")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "credential_locked"


@pytest.mark.django_db
def test_youth_token_authenticates_youth_submissions(client, youth_cred):
    _, raw = _issue_raw_token(youth_cred)
    client.credentials(HTTP_AUTHORIZATION=f"Youth {raw}")
    resp = client.get("/api/v1/youth/submissions/")
    assert resp.status_code == 200, resp.content


@pytest.mark.django_db
def test_youth_token_cannot_access_staff_endpoints(client, youth_cred):
    _, raw = _issue_raw_token(youth_cred)
    client.credentials(HTTP_AUTHORIZATION=f"Youth {raw}")
    resp = client.get("/api/v1/staff/youths/")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"


@pytest.mark.django_db
def test_expired_youth_token_rejected(client, youth_cred):
    token, raw = _issue_raw_token(youth_cred)
    token.expires_at = timezone.now() - timedelta(seconds=1)
    token.save(update_fields=["expires_at"])
    client.credentials(HTTP_AUTHORIZATION=f"Youth {raw}")
    assert client.get("/api/v1/youth/submissions/").status_code == 401


@pytest.mark.django_db
def test_revoked_youth_token_rejected(client, youth_cred):
    token, raw = _issue_raw_token(youth_cred)
    revoke_youth_token(token)
    client.credentials(HTTP_AUTHORIZATION=f"Youth {raw}")
    assert client.get("/api/v1/youth/submissions/").status_code == 401


@pytest.mark.django_db
def test_youth_logout_revokes_token(client, youth_cred):
    _, raw = _issue_raw_token(youth_cred)
    client.credentials(HTTP_AUTHORIZATION=f"Youth {raw}")
    resp = client.post("/api/v1/youth/auth/logout/", {}, format="json")
    assert resp.status_code == 200
    assert client.get("/api/v1/youth/submissions/").status_code == 401


@pytest.mark.django_db
def test_malformed_youth_token_unauthenticated(client, youth_cred):
    client.credentials(HTTP_AUTHORIZATION="Youth not-a-token")
    resp = client.get("/api/v1/youth/submissions/")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthenticated"


# ------------------------------------------- authentication class, directly
class _YouthEchoView(APIView):
    authentication_classes = [YouthTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            "username": request.youth_credential.username,
            "is_staff": request.user.is_staff,
            "is_superuser": request.user.is_superuser,
        })


class _StaffOnlyView(APIView):
    authentication_classes = [YouthTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Staff-only gate of the kind staff permission classes use.
        if not request.user.is_staff:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Staff only.")
        return Response({"ok": True})


@pytest.mark.django_db
def test_youth_authentication_class_proxy(youth_cred):
    _, raw = _issue_raw_token(youth_cred)
    factory = APIRequestFactory()
    request = factory.get("/", HTTP_AUTHORIZATION=f"Youth {raw}")
    resp = _YouthEchoView.as_view()(request)
    assert resp.status_code == 200, resp.data
    assert resp.data["username"] == "youth-001"
    assert resp.data["is_staff"] is False
    assert resp.data["is_superuser"] is False


@pytest.mark.django_db
def test_youth_proxy_fails_staff_permission(youth_cred):
    _, raw = _issue_raw_token(youth_cred)
    factory = APIRequestFactory()
    request = factory.get("/", HTTP_AUTHORIZATION=f"Youth {raw}")
    resp = _StaffOnlyView.as_view()(request)
    assert resp.status_code == 403
