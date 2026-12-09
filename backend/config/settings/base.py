"""Base settings. Secrets come from the environment; never commit .env."""
import os
from pathlib import Path
import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent
env = environ.Env(DJANGO_DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env", overwrite=True)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "apps.core",
    "apps.accounts",
    "apps.geography",
    "apps.config_rules",
    "apps.people",
    "apps.training",
    "apps.seasons",
    "apps.land",
    "apps.inputs",
    "apps.forms",
    "apps.fieldwork",
    "apps.harvest",
    "apps.accounting",
    "apps.projects",
    "apps.reporting",
    "apps.messaging",
    "apps.integrations",
    "apps.audit",
    "apps.sync",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.authentication.YouthTokenStaffBlockMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates",
              "DIRS": [], "APP_DIRS": True,
              "OPTIONS": {"context_processors": [
                  "django.template.context_processors.debug",
                  "django.template.context_processors.request",
                  "django.contrib.auth.context_processors.auth",
                  "django.contrib.messages.context_processors.messages"]}}]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

AUTH_USER_MODEL = "accounts.StaffUser"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
TIME_ZONE = "Africa/Nairobi"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Database: DATABASE_URL (PostgreSQL in prod) or SQLite fallback for local checks.
import dj_database_url
DATABASES = {"default": dj_database_url.config(
    default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}", conn_max_age=600)}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache",
                      "LOCATION": env("REDIS_URL", default="redis://localhost:6379/0")},
            # Throttling must not depend on Redis being up (it is not in
            # local/test runs): a local-memory cache for rate limits only.
            "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                         "LOCATION": "throttle-cache"}}
CELERY_BROKER_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = env("REDIS_URL", default="redis://localhost:6379/0")
CELERY_TASK_ALWAYS_EAGER = False
CELERY_BEAT_SCHEDULE = {
    "generate-obligations-daily": {"task": "apps.forms.tasks.generate_obligations", "schedule": 86400.0},
    "obligation-status-sweep-hourly": {"task": "apps.forms.tasks.obligation_status_sweep", "schedule": 3600.0},
    "send-due-reminders-daily": {"task": "apps.messaging.tasks.send_due_reminders", "schedule": 86400.0},
    "overdue-escalations-daily": {"task": "apps.messaging.tasks.send_overdue_escalations", "schedule": 86400.0},
    "approval-reminders-daily": {"task": "apps.messaging.tasks.send_approval_reminders", "schedule": 86400.0},
    "payment-retry-15min": {"task": "apps.integrations.tasks.payment_retry", "schedule": 900.0},
    "mpesa-reconcile-hourly": {"task": "apps.integrations.tasks.mpesa_reconcile", "schedule": 3600.0},
    "indicator-snapshot-nightly": {"task": "apps.reporting.tasks.indicator_snapshot", "schedule": 86400.0},
    "outbox-relay-minute": {"task": "apps.core.tasks.outbox_relay", "schedule": 60.0},
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # JWT first: its WWW-Authenticate header keeps DRF 401s as 401
        # (DRF coerces 401 -> 403 when the first authenticator has no
        # authenticate header; SessionAuthentication has none).
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
        "apps.accounts.authentication.YouthTokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "EXCEPTION_HANDLER": "apps.core.exceptions.standard_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",
        "youth_token": "5/min",
        "refresh": "20/min",
        "anon": "100/min",
        "user": "1000/min",
    },
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}
# Staff JWT (SimpleJWT): 15-min access, 1-day refresh, rotation + blacklist.
from datetime import timedelta as _timedelta
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": _timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": _timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# Auth policy (7.1/7.2).
YOUTH_TOKEN_TTL_DAYS = 30
STAFF_LOCKOUT_ATTEMPTS = 5
STAFF_LOCKOUT_MINUTES = 15
YOUTH_LOCKOUT_ATTEMPTS = 5
YOUTH_LOCKOUT_MINUTES = 15

SPECTACULAR_SETTINGS = {
    "TITLE": "Youth Agriculture Project API",
    "DESCRIPTION": "Staff + youth reporting API for the youth agriculture project (v2.0 design).",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default="")
DEFAULT_CURRENCY = "KES"
