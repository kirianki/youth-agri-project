"""Production: fail fast on missing required settings."""
import os
from .base import *  # noqa
DEBUG = False
for _var in ("DJANGO_SECRET_KEY", "DATABASE_URL", "FIELD_ENCRYPTION_KEY"):
    if not os.environ.get(_var):
        raise RuntimeError(f"Production requires {_var} to be set")
if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise RuntimeError("Production requires PostgreSQL via DATABASE_URL")
SECURE_HSTS_SECONDS = 31536000
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
