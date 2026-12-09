import uuid

from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.core.cache import caches
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.exceptions import error_payload
from apps.core.views import ScopedModelViewSet
from .authentication import YouthTokenAuthentication
from .models import StaffUser, YouthCredential, YouthToken
from .serializers import StaffUserSerializer
from .services import (
    AuthError,
    authenticate_staff,
    enrol_totp,
    issue_mfa_challenge,
    issue_youth_token,
    record_refresh_family,
    revoke_refresh_token,
    revoke_youth_token,
    rotate_staff_refresh,
    verify_mfa_challenge,
)


class ScopedThrottle(ScopedRateThrottle):
    """Scoped rate throttle backed by the locmem ``throttle`` cache.

    The default cache is Redis, which is not up in local/test runs; rate
    limits must not 500 when Redis is down. Rates come from settings
    (``DEFAULT_THROTTLE_RATES``): login 10/min, youth_token 5/min.
    """

    cache = caches["throttle"]


def _auth_error_response(exc):
    return Response(error_payload(exc.code, exc.message), status=exc.status)


def _issue_staff_tokens(user):
    """Mint a JWT pair for a staff user and record its refresh family."""
    refresh = RefreshToken.for_user(user)
    record_refresh_family(
        owner_type="staff", owner_id=str(user.pk),
        family_id=uuid.UUID(str(refresh["jti"])))
    return refresh


def _staff_login_response(request, user):
    django_login(request, user)
    refresh = _issue_staff_tokens(user)
    return Response({
        "user": StaffUserSerializer(user).data,
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "mfa_required": False,
    })


class StaffUserViewSet(ScopedModelViewSet):
    queryset = StaffUser.objects.all(); serializer_class = StaffUserSerializer
    def get_queryset(self):
        return StaffUser.objects.all()  # user admin is PM/SYS only via permissions in prod


@extend_schema(responses=StaffUserSerializer)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    return Response(StaffUserSerializer(request.user).data)


class StaffLoginView(APIView):
    """POST /api/v1/auth/login/ — staff email+password.

    Session login + JWT pair. If the user has 2FA enabled, returns
    ``{"mfa_required": true, "mfa_methods": ["totp"], "mfa_token": ...}``
    instead of tokens; the signed ``mfa_token`` must be exchanged at
    ``mfa/verify/`` with a 6-digit TOTP code.
    """

    permission_classes = [AllowAny]
    throttle_classes = [ScopedThrottle]
    throttle_scope = "login"

    def post(self, request):
        email = (request.data.get("email") or "").strip()
        password = request.data.get("password") or ""
        if not email or not password:
            return Response(
                error_payload("invalid_credentials", "Email and password are required.",
                              fields={"email": ["This field is required."]} if not email else {}),
                status=status.HTTP_400_BAD_REQUEST)
        try:
            user = authenticate_staff(email, password)
        except AuthError as exc:
            return _auth_error_response(exc)
        if user.two_factor_enabled:
            return Response({
                "mfa_required": True,
                "mfa_methods": ["totp"],
                "mfa_token": issue_mfa_challenge(user),
            })
        return _staff_login_response(request, user)


class StaffLogoutView(APIView):
    """POST /api/v1/auth/logout/ — session logout + refresh blacklist."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if refresh_token:
            revoke_refresh_token(refresh_token)
        django_logout(request)
        return Response({"detail": "Logged out."})


class StaffRefreshView(APIView):
    """POST /api/v1/auth/refresh/ — rotate a refresh token (reuse-detected)."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedThrottle]
    throttle_scope = "refresh"

    def post(self, request):
        try:
            tokens = rotate_staff_refresh(request.data.get("refresh"))
        except AuthError as exc:
            return _auth_error_response(exc)
        return Response(tokens)


class MfaEnrolView(APIView):
    """POST /api/v1/auth/mfa/enrol/ — generate a TOTP secret for the caller.

    Stores the secret and enables 2FA. The secret is returned once so the
    user can enrol it in an authenticator app.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        secret, uri = enrol_totp(request.user)
        return Response({
            "totp_secret": secret,
            "provisioning_uri": uri,
            "mfa_enabled": True,
        })


class MfaVerifyView(APIView):
    """POST /api/v1/auth/mfa/verify/ — exchange mfa_token + 6-digit code."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedThrottle]
    throttle_scope = "login"

    def post(self, request):
        try:
            user = verify_mfa_challenge(
                request.data.get("mfa_token"), request.data.get("code"))
        except AuthError as exc:
            return _auth_error_response(exc)
        return _staff_login_response(request, user)


class YouthTokenView(APIView):
    """POST /api/v1/youth/auth/token/ — username + PIN + device_uuid.

    Returns the raw token exactly once (only its sha256 hash is stored).
    """

    permission_classes = [AllowAny]
    throttle_classes = [ScopedThrottle]
    throttle_scope = "youth_token"

    def post(self, request):
        username = (request.data.get("username") or "").strip()
        pin = request.data.get("pin") or ""
        device_uuid = request.data.get("device_uuid")
        device_label = request.data.get("device_label")
        if not username or not pin or not device_uuid:
            return Response(
                error_payload("invalid_credentials", "username, pin and device_uuid are required."),
                status=status.HTTP_400_BAD_REQUEST)
        credential = YouthCredential.objects.filter(username=username).first()
        if credential is None:
            return Response(
                error_payload("invalid_credentials", "Invalid username or PIN."),
                status=status.HTTP_401_UNAUTHORIZED)
        try:
            token, raw_token = issue_youth_token(
                credential, pin, device_uuid, device_label=device_label)
        except AuthError as exc:
            return _auth_error_response(exc)
        return Response({
            "token": raw_token,
            "expires_at": token.expires_at.isoformat(),
            "credential": {
                "username": credential.username,
                "owner_type": credential.owner_type,
                "youth_id": str(credential.youth_id) if credential.youth_id else None,
                "group_id": str(credential.group_id) if credential.group_id else None,
            },
            "device_uuid": str(token.device_uuid),
        })


class YouthLogoutView(APIView):
    """POST /api/v1/youth/auth/logout/ — revoke the calling youth token."""

    authentication_classes = [YouthTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = getattr(request, "auth", None)
        if not isinstance(token, YouthToken):
            return Response(
                error_payload("not_youth_token", "A youth token is required."),
                status=status.HTTP_400_BAD_REQUEST)
        revoke_youth_token(token)
        return Response({"detail": "Logged out."})
