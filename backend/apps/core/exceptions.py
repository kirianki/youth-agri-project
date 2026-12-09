"""Standard API error shape.

Every DRF error is rendered as::

    {"error": {"code": ..., "message": ..., "fields": {}, "request_id": ...}}

``code`` is the DRF error code (normalised: authentication problems become
``unauthenticated``, permission problems ``forbidden``). Validation errors
populate ``fields`` as ``{field: [messages]}``.
"""
import uuid

from rest_framework import status as http_status
from rest_framework.exceptions import ErrorDetail
from rest_framework.views import exception_handler


def _flatten(detail):
    if isinstance(detail, dict):
        parts = []
        for key, value in detail.items():
            parts.append(f"{key}: {_flatten(value)}")
        return "; ".join(parts)
    if isinstance(detail, (list, tuple)):
        return "; ".join(str(_flatten(item)) for item in detail)
    return str(detail)


def _fields(detail):
    if not isinstance(detail, dict):
        return {}
    out = {}
    for key, value in detail.items():
        if isinstance(value, (list, tuple)):
            out[str(key)] = [str(item) for item in value]
        else:
            out[str(key)] = [str(value)]
    return out


def _code_for(exc):
    try:
        code = exc.get_codes()
    except Exception:
        code = None
    if isinstance(code, dict):
        code = next(iter(code.values()), None)
    if isinstance(code, (list, tuple)):
        code = code[0] if code else None
    code = str(code) if code else "error"
    return {
        "not_authenticated": "unauthenticated",
        "authentication_failed": "unauthenticated",
        "permission_denied": "forbidden",
    }.get(code, code)


def standard_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    detail = getattr(exc, "detail", None)
    code = _code_for(exc)
    if code == "error" and response.status_code >= 500:
        code = "server_error"
    response.data = {
        "error": {
            "code": code,
            "message": _flatten(detail) if detail is not None else "An error occurred.",
            "fields": _fields(detail),
            "request_id": str(uuid.uuid4()),
        }
    }
    return response


def error_payload(code, message, fields=None):
    """Build the standard error body for hand-rolled (non-exception) errors."""
    return {
        "error": {
            "code": code,
            "message": message,
            "fields": fields or {},
            "request_id": str(uuid.uuid4()),
        }
    }
