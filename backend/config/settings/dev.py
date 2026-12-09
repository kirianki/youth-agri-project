from .base import *  # noqa
DEBUG = True
ALLOWED_HOSTS = ["*"]
CELERY_TASK_ALWAYS_EAGER = True
# Local SQLite check DB is the default from base.py.
