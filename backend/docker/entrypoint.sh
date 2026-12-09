#!/bin/sh
# Entrypoint for web / worker / beat. Waits for PostgreSQL (when
# DATABASE_URL points at Postgres), then optionally runs migrations and
# collectstatic, then execs the container command.
#   RUN_MIGRATIONS=1    run `python3 manage.py migrate --noinput`
#   RUN_COLLECTSTATIC=1 run `python3 manage.py collectstatic --noinput`
set -e

# Wait for the database to accept connections (Postgres only; SQLite skips).
python3 - <<'PY'
import os, sys, time
url = os.environ.get("DATABASE_URL", "")
if url.startswith(("postgres://", "postgresql://")):
    import psycopg
    for attempt in range(30):
        try:
            with psycopg.connect(url, connect_timeout=2):
                print("Database is ready.")
                break
        except Exception as exc:  # noqa: BLE001 - retry until timeout
            print(f"Waiting for database ({attempt + 1}/30): {exc}")
            time.sleep(2)
    else:
        print("Database did not become ready in time.", file=sys.stderr)
        sys.exit(1)
else:
    print("DATABASE_URL is not Postgres; skipping database wait.")
PY

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    echo "Running migrations..."
    python3 manage.py migrate --noinput
fi

if [ "${RUN_COLLECTSTATIC:-0}" = "1" ]; then
    echo "Collecting static files..."
    python3 manage.py collectstatic --noinput
fi

exec "$@"
