# Youth Agriculture Project — Django backend
# Production image: Python 3.12 slim, Django + Gunicorn, non-root user.
# Static files are collected at build time (dev settings, dummy secret) and
# again at container start by the entrypoint; migrations run in the
# entrypoint when RUN_MIGRATIONS=1 (web service only, see docker-compose.yml).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /app

# curl is used by the web healthcheck; nothing else is needed at runtime
# (psycopg[binary] ships its own libpq, so no build tools are required).
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user: the app never runs as root inside the container.
RUN groupadd -r app && useradd -r -g app -d /app app

COPY requirements/ ./requirements/
RUN pip install --upgrade pip \
    && pip install -r requirements/base.txt

COPY --chown=app:app . .
COPY --chown=app:app docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh \
    && mkdir -p /app/staticfiles /app/media \
    && chown -R app:app /app/staticfiles /app/media

# Collect static files into /app/staticfiles so the image ships them.
# Build-time only: a throwaway secret and SQLite, no database is touched.
RUN DJANGO_SECRET_KEY=build-only-dummy-secret \
    DJANGO_SETTINGS_MODULE=config.settings.dev \
    python manage.py collectstatic --noinput

USER app
EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120"]
