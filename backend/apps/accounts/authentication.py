"""Youth token authentication (7.2) + namespace guard for youth tokens.

Youth tokens are device-bound, sha256-hashed bearer tokens sent as
``Authorization: Youth <raw-token>``. They are hard-limited to the youth
API namespace: a *valid* youth token presented to a staff endpoint (or to
the staff ``/auth/me/`` endpoint) gets a 403 from
:class:`YouthTokenStaffBlockMiddleware` before any view runs, so a youth
credential can never read staff data even though the staff viewsets only
require ``IsAuthenticated``.
"""
import hashlib
import re
import uuid

from django.http import JsonResponse
from django.utils import timezone
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed


class YouthTokenAuthenticationExtension(OpenApiAuthenticationExtension):
    """Register the Youth token scheme with drf-spectacular so the
    generated OpenAPI schema documents it (and stops warning per view)."""

    target_class = "apps.accounts.authentication.YouthTokenAuthentication"
    name = "YouthToken"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization",
            "description": "Youth token: `Authorization: Youth <raw-token>`.",
        }

from .enums import CredentialStatus
from .models import StaffRegionScope, YouthCredential, YouthToken

_RAW_TOKEN_RE = re.compile(r"^[0-9a-f]{32}\.[0-9a-f]{32}$")


def hash_youth_token(raw_token):
    """sha256 hex digest of a raw youth token. The raw token is never stored."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class YouthUserProxy:
    """Stand-in ``request.user`` for an authenticated youth credential.

    Satisfies DRF ``IsAuthenticated`` (``is_authenticated=True``) but is
    explicitly *not* staff: ``is_staff``/``is_superuser`` are False, so any
    permission class that checks staff status denies it. It carries the
    credential and its youth/group accessors, and an empty region scope so
    ``ScopedModelViewSet`` returns no staff-scoped rows for it.
    """

    is_authenticated = True
    is_anonymous = False
    is_staff = False
    is_superuser = False
    is_active = True

    def __init__(self, credential, token):
        self.youth_credential = credential
        self.youth_token = token
        self.credential = credential
        self.pk = credential.pk
        self.id = credential.pk
        self.username = credential.username

    @property
    def youth(self):
        return self.youth_credential.youth

    @property
    def group(self):
        return self.youth_credential.group

    @property
    def youth_id(self):
        return self.youth_credential.youth_id

    @property
    def group_id(self):
        return self.youth_credential.group_id

    @property
    def owner_type(self):
        return self.youth_credential.owner_type

    @property
    def assigned_regions(self):
        # Youth credentials hold no staff region scope.
        return StaffRegionScope.objects.none()

    def has_perm(self, perm, obj=None):
        return False

    def has_module_perms(self, app_label):
        return False

    def __str__(self):
        return f"youth:{self.youth_credential.username}"

    def __eq__(self, other):
        return isinstance(other, YouthUserProxy) and other.pk == self.pk

    def __hash__(self):
        return hash(self.pk)


def validate_youth_token(raw_token, *, update_last_used=True):
    """Validate a raw youth token string.

    Returns ``(YouthUserProxy, YouthToken)``. Raises
    :class:`AuthenticationFailed` (code ``unauthenticated``) for a malformed,
    unknown, revoked, expired, suspended/revoked-credential, or locked token.
    """
    if not raw_token or not _RAW_TOKEN_RE.match(raw_token.strip()):
        raise AuthenticationFailed(
            "Invalid youth token.", code="unauthenticated")
    token_hash = hash_youth_token(raw_token.strip())
    try:
        token = YouthToken.objects.select_related("credential").get(
            token_hash=token_hash)
    except YouthToken.DoesNotExist:
        raise AuthenticationFailed(
            "Invalid youth token.", code="unauthenticated")
    if token.is_revoked:
        raise AuthenticationFailed(
            "Youth token has been revoked.", code="unauthenticated")
    if token.is_expired:
        raise AuthenticationFailed(
            "Youth token has expired.", code="unauthenticated")
    credential = token.credential
    if credential.status != CredentialStatus.ACTIVE:
        raise AuthenticationFailed(
            "Youth credential is not active.", code="unauthenticated")
    if credential.locked_until and credential.locked_until > timezone.now():
        raise AuthenticationFailed(
            "Youth credential is locked.", code="unauthenticated")
    if update_last_used:
        now = timezone.now()
        YouthToken.objects.filter(pk=token.pk).update(last_used_at=now)
        token.last_used_at = now
        YouthCredential.objects.filter(pk=credential.pk).update(last_used_at=now)
    return YouthUserProxy(credential, token), token


class YouthTokenAuthentication(BaseAuthentication):
    """DRF authentication for ``Authorization: Youth <raw-token>``.

    Only handles the ``Youth`` scheme; any other scheme returns ``None`` so
    Session/JWT authentication can handle the request. Sets
    ``request.youth_credential`` on success.
    """

    keyword = "Youth"

    def authenticate(self, request):
        auth = get_authorization_header(request).split()
        if not auth or auth[0].lower() != self.keyword.lower().encode():
            return None
        if len(auth) != 2:
            raise AuthenticationFailed(
                "Invalid youth token header.", code="unauthenticated")
        raw_token = auth[1].decode("utf-8", errors="ignore")
        user, token = validate_youth_token(raw_token)
        request.youth_credential = user.youth_credential
        return (user, token)

    def authenticate_header(self, request):
        return self.keyword


class YouthTokenStaffBlockMiddleware:
    """403 any *valid* youth token presented to staff namespaces.

    Runs before the view: if the request carries a valid ``Youth`` token and
    targets ``/api/v1/staff/`` or ``/api/v1/auth/me/``, return 403 in the
    standard error shape. Invalid/expired youth tokens fall through so DRF
    authentication returns its usual 401.
    """

    _BLOCKED_PREFIXES = ("/api/v1/staff/",)
    _BLOCKED_EXACT = ("/api/v1/auth/me/",)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if path.startswith(self._BLOCKED_PREFIXES) or path in self._BLOCKED_EXACT:
            auth = request.headers.get("Authorization", "")
            if auth.startswith("Youth "):
                try:
                    validate_youth_token(auth[6:].strip(), update_last_used=False)
                except AuthenticationFailed:
                    pass  # Let DRF auth return 401 for a bad token.
                else:
                    return JsonResponse(
                        {"error": {
                            "code": "forbidden",
                            "message": "Youth tokens cannot access staff endpoints.",
                            "fields": {},
                            "request_id": str(uuid.uuid4()),
                        }},
                        status=403,
                    )
        return self.get_response(request)
