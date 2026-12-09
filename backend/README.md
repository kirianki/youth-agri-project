# Youth Agriculture Project — Django backend

Modular-monolith backend for the 3-year, grant-funded youth agriculture
project in Kenya (v2.0 business design / 47-section technical design).
Python 3.12+, Django 5.2 LTS + Django REST Framework, OpenAPI via
drf-spectacular, Celery on Redis, PostgreSQL in production, SQLite for
local skeleton checks.

## Completion status (2026-12-09)

The backend is complete against the 47-section technical design
(280 tests passing — see below). What was finished in the completion
pass:

- **Auth:** `POST /api/v1/auth/login/` (session + JWT, lockout after 5
  failures, MFA enrol/verify with real TOTP), `/logout/`, `/refresh/`
  (rotation + reuse detection revokes all families), youth token auth
  `POST /api/v1/youth/auth/token/` (username + PIN, group-or-individual,
  device-bound, 30-day expiry, scoped to own rows only).
- **Youth API:** `/youth/me/`, `/youth/forms/`, `/youth/obligations/`,
  `/youth/config/`, submissions (idempotent, server-side answer
  validation), media upload, `/youth/sync/` batch intake.
- **Staff API:** all §34.1 resources (regions, seasons, crops, stores,
  purchase requests, goods receipts, aggregations, sales, workplan
  items, meetings, approvals, audit read-only, sync-health, staff-users)
  plus guarded `transition` actions, version-checked PATCH (409 on
  stale), maker-checker, and the §34.2 actions (settlement compute/
  approve, payment batch/approve/send/reverse, journal post/reverse,
  period close, config approve/effective, report-draft generate/
  sign-off/send, obligations generate/summary, calendar ICS).
- **Integrations:** Daraja B2C send + result/timeout webhooks (idempotent,
  status-query before retry, never re-send on timeout), SMS/USSD adapter
  with all 13 templates, AI reporting (figures locked first, narrative
  only, hallucination check, human sign-off), notifications/reminders/
  escalations, outbox handlers, and the §39 posting matrix.
- **Providers run in mock mode by default** (`MPESA_MOCK_MODE`,
  `SMS_MOCK_MODE`, `AI_MOCK_MODE` — all default true). Set the flag to
  `false` **and** supply real credentials/URLs to go live; never commit
  real credentials.

Honestly still not done / known limits:

- Live Daraja, SMS provider and AI provider credentials are not
  configured or tested end-to-end — mock mode only in this repo.
- `docker compose up` was validated by config parsing only on the build
  machine (Docker was not installed there); run it on a Docker machine
  as the first real check.
- The Flutter app has not yet been run against the live backend
  (no Flutter SDK on the build machine) — run its live sign-in + submit
  flow before the first training cohort. The Next.js "backend gap"
  messages in its UI copy are now out of date (its README is updated).
- Payment reversal is implemented as a new B2C BusinessPayment to the
  same payee, not Daraja's TransactionReversal API — confirm with the
  client which one they expect.
- `sync-health`'s `last_obligation_sweep_at` is proxied from the latest
  obligation `updated_at` (no persisted sweep timestamp).
- Models with no region path (Crop, Account, Fund, Budget, ConfigSetting,
  ApprovalRequest, JournalEntry, AuditLog) are visible to any
  authenticated staff member; land viewsets keep their pre-existing
  unscoped `get_queryset` overrides.

## Who can log in

- **Project staff only** hold back-office accounts (web + staff field app).
- **Youths** have limited credentials for the offline reporting app only
  (group or individual credential, own forms/reports only).
- Donors, landowners, suppliers and buyers have **no login** — staff manage
  them as registers (`people.RegisterParty`).

## Quick start (local)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements/dev.txt
cp .env.example .env        # edit DJANGO_SECRET_KEY if you like
python manage.py migrate
python manage.py seed_reference_data
python manage.py createsuperuser
python manage.py runserver
```

- API docs (OpenAPI / Swagger): http://127.0.0.1:8000/api/schema/ and `/api/docs/`
- Committed OpenAPI snapshot: `docs/openapi.yaml` (259 paths) — regenerate
  with `python manage.py spectacular --file docs/openapi.yaml` and review
  the diff like code before committing. Note: 25 APIViews (login, youth
  token/forms, webhooks, etc.) show spectacular "unable to guess
  serializer" notices — their paths are in the schema with descriptions
  but generic response bodies; viewset endpoints carry full schemas.
- Admin: http://127.0.0.1:8000/admin/ — operations tool only; it never
  bypasses approvals, maker-checker, audit or scope checks.
- Celery worker (needs Redis running): `celery -A config worker -l info`
- Celery Beat: `celery -A config beat -l info`
- Tests: `pytest`
- Checks: `python manage.py check` and `python manage.py makemigrations --check --dry-run`

## Run with Docker (PostgreSQL 16 + Redis)

Docker Compose runs five services from one image: `web` (Django/Gunicorn),
`worker` (Celery), `beat` (Celery Beat, scheduled jobs), `redis`, and `db`
(PostgreSQL 16, named volume `pgdata`, healthchecked). All secrets come
from `.env` — nothing secret is hardcoded in `docker-compose.yml`.

```bash
cp .env.example .env
# Edit .env and set real values for at least:
#   DJANGO_SECRET_KEY  (long random string)
#   POSTGRES_PASSWORD  (strong password)
#   FIELD_ENCRYPTION_KEY  (generate with:
#     python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
#   ALLOWED_HOSTS  (your domain, e.g. app.example.org — prod rejects "*"
#     unless you set it explicitly)

docker compose up --build -d        # build the image, start all services
docker compose ps                   # web should show "healthy"
docker compose logs -f web          # follow the web logs (Ctrl-C to stop)

# Migrations run automatically in the web entrypoint on start.
# Create a superuser and seed reference data (roles, config defaults,
# starter chart of accounts, SMS templates):
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py seed_reference_data

# Open the app:
#   API docs:  http://localhost:8000/api/schema/ and /api/docs/
#   Admin:     http://localhost:8000/admin/
```

Other Docker commands:

```bash
docker compose config               # validate the rendered Compose file
docker compose exec web pytest      # run the full test suite in Docker
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run \
  core accounts geography config_rules people training seasons land inputs \
  forms fieldwork harvest accounting projects reporting messaging \
  integrations audit sync
docker compose exec db psql -U youth_agri -d youth_agri   # psql into Postgres
docker compose down                 # stop everything (data in volumes is kept)
docker compose down -v              # stop AND delete all data (pgdata, redisdata)
```

Notes:

- The image is built from `Dockerfile` (Python 3.12 slim, non-root `app`
  user, Gunicorn). Static files are collected at build time and again on
  start; they land in the shared `staticfiles` volume for a reverse proxy
  (e.g. nginx) to serve — Gunicorn itself does not serve static files.
- Celery Beat's schedule file lives in the `beatdata` volume, so scheduled
  jobs (obligation generation, status sweeps, due reminders, outbox relay)
  survive container restarts.
- `.dockerignore` keeps `.venv/`, `__pycache__/`, `db.sqlite3`, `.env` and
  `.git/` out of the build context.
- Docker is not required: the local (non-Docker) instructions above still
  work, using SQLite for quick checks and any PostgreSQL via `DATABASE_URL`.

## Production settings

`config/settings/prod.py` requires `DATABASE_URL` (PostgreSQL),
`DJANGO_SECRET_KEY`, `ALLOWED_HOSTS` and `FIELD_ENCRYPTION_KEY`; it fails
fast if any are missing. Run migrations as a release step, run the app
(Gunicorn) and Celery workers as separate processes from one container image.

## Layout

```
config/                 project settings (base/dev/staging/prod), urls, celery
apps/
  core/                 BaseModel, code sequences, outbox, encrypted fields, money
  accounts/             StaffUser (custom user), scopes, youth credentials, devices
  geography/            Project, Region, Site
  config_rules/         settings, versions, rule snapshots, approvals, rules engine
  people/               youths, groups, registers, eligibility, consent
  training/             consultation, TOT, cohorts, attendance, assessments
  seasons/              seasons, crops, growth stages, crop calendar
  land/                 parcels, leases, plots, allocations
  inputs/               catalogue, procurement, stock, distribution
  forms/                form builder, assignments, obligations, submissions
  fieldwork/            visits, issues, interventions
  harvest/              lots, grading, aggregation, sale, settlement, payments
  accounting/           chart of accounts, journals, budgets, reconciliation
  projects/             workplan, calendar, tasks, milestones, risks, meetings
  reporting/            indicators, AI report drafts with human sign-off
  messaging/            templates, notifications (SMS/USSD/email)
  integrations/         M-Pesa Daraja transactions, provider adapters
  audit/                append-only audit log, document register
  sync/                 sync batches, idempotency keys
```

Every app follows the same shape: `models.py` (invariants + constraints
only), `enums.py`, `services.py` (all writes), `selectors.py` (all scoped
reads), `serializers.py`, `views.py` (thin), `tasks.py` (Celery).

Money is always `Decimal` (`DecimalField(14,2)`); never float. Settled
records are never rewritten — corrections are reversals. Config is
versioned and effective-dated; every material transaction stores a rule
snapshot. See `docs` in the technical design MD (section 28+) for the
field-by-field model, API catalogue and settlement/posting rules.
