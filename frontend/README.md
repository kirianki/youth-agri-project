# Youth Agriculture Project — Next.js Staff Back Office

Staff-only web back office for the 3-year, grant-funded youth agriculture
project in Kenya (v2.0 business design / 47-section technical design).
Next.js (App Router, TypeScript) + React + Tailwind CSS, talking to the
Django + DRF backend.

## Who can log in

- **Project staff only** hold back-office accounts (this app).
- **Youths** use the offline Flutter reporting app only (group or individual
  credential, own forms/reports only).
- Donors, landowners, suppliers and buyers have **no login** — staff manage
  them as registers (`/registers`).

## Quick start

```bash
# 1. Start the Django backend (from youth-agri-django-project/)
python manage.py migrate          # first run only — brings db.sqlite3 up to date
python manage.py seed_reference_data   # roles, config defaults, chart of accounts
python manage.py createsuperuser  # first staff account (or create one in /admin/users)
python manage.py runserver        # http://127.0.0.1:8000

# 2. This frontend
cp .env.example .env.local       # NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
npm install
npm run dev                      # http://localhost:3000
npm run build                    # production build
npm run typecheck                # tsc --noEmit
```

The browser never calls Django cross-origin: `src/app/api/[...path]/route.ts` proxies `/api/*` to `NEXT_PUBLIC_API_URL`
(read at runtime by the server), so Django session cookies and CSRF work
same-origin. In production set `NEXT_PUBLIC_API_URL` in the runtime
environment to the Django origin.

## Demo mode (no backend needed)

```bash
NEXT_PUBLIC_DEMO_MODE=true npm run dev
```

Every screen shows a **DEMO DATA** banner and serves clearly-labelled mock
data from `src/lib/mock.ts`. Live mode (default) talks to the real API and
shows honest error states if the backend is down.

## What is built

- **Auth** — Django session auth. Sign-in is `POST /api/v1/auth/login/`
  (email + password; session + JWT pair). Five failed attempts lock the
  account for 15 minutes (403 `account_locked`); accounts with TOTP 2FA get
  an MFA challenge exchanged at `POST /auth/mfa/verify/` with a 6-digit
  code. Sign-out is `POST /auth/logout/` (session logout + refresh
  blacklist); `POST /auth/refresh/` rotates the JWT pair. Role/scope-aware
  UI only: hiding a button is never the control — the Django API enforces
  roles, scopes and maker-checker on every request (design §7, §33).
- **PM cockpit** (`/`) — live `GET /staff/dashboard/pm/`: overdue reports,
  tasks due this week, blocked tasks, open risks, next-report-due panel,
  upcoming events.
- **Calendar** (`/calendar`) — month grid from `/staff/calendar-events/`,
  with a Download .ics link (`GET /staff/calendar/export.ics`).
- **Workplan & Gantt** (`/projects`) — workplan items, tasks and milestones
  on one timeline (`/staff/workplan-items/`, `/staff/tasks/`,
  `/staff/milestones/`).
- **Resource pages** — youths, groups, training/TOT, registers, parcels,
  leases, plots, allocations, input catalogue, purchase orders,
  distributions, form definitions, submissions (review queue), obligations,
  field visits, issues, harvest lots, aggregations, sales, settlements,
  payments, payment batches, chart of accounts, accounting periods,
  journals, budgets, tasks, workplan items, meetings, milestones, risks,
  report drafts, config settings/versions, approvals, audit log, staff
  users, regions, seasons, crops, sites, stores, goods receipts. Each has
  search, status/region/season filters (region and season are now name
  dropdowns loaded from `/staff/regions/` and `/staff/seasons/`, not ID
  text), pagination, a create form whose fields match the serializer's
  required fields (lookups for region, season crop, plot, store, supplier,
  officer/assignee/owner…), a detail drawer with a **guarded status change**
  (POST …/transition/ with a reason for the audit trail; 409 on an illegal
  move, 403 maker_checker when the maker tries to approve their own
  record) and soft delete. Creates send an `Idempotency-Key`.
- **Actions, wired where they belong** — settlement compute (lot + optional
  price; rules resolve from config and are snapshotted) and approve;
  payment approve / send (M-Pesa B2C) / reverse and batch creation;
  journal post / reverse; accounting-period close; config-version approve;
  report-draft generate / sign-off / send; approvals decide (approve /
  reject); submission accept / query; harvest-lot grade; aggregation sell;
  distribution issue / acknowledge; issue resolve / escalate; training
  complete. Every action has a confirmation dialog and maker-checker
  messaging where the backend requires a second approver.
- **Approvals inbox** (`/approvals`) — second-person approvals requested
  by the system; **Audit log** (`/audit`) — read-only, append-only;
  **Sync health** (`/sync-health`) — outbox backlog, recent sync batches,
  failed payments, last obligation sweep.
- **M&E & donor reports** (`/reports`) — generate a draft (figures computed
  and locked, AI narrative), then human sign-off before sending; nothing is
  sent without a named sign-off.
- **Configuration** (`/config`) — versioned, effective-dated settings;
  transactions store rule snapshots.
- **Staff & access** (`/admin/users`) — real staff-user list and create
  (`GET /api/v1/staff/staff-users/`). Accounts created here have no
  password set — set one in the Django admin before the person signs in.

## API types — generated, not hand-invented

`src/lib/api-types.ts` is generated from the backend's live OpenAPI
schema with openapi-typescript. Regenerate after any backend change:

```bash
# from the Django project:
python manage.py spectacular --file ../youth-agri-nextjs-frontend/openapi.yaml
cd ../youth-agri-nextjs-frontend
npm run gen:types
```

`openapi.yaml` (1.1 MB, 259 paths, 270 component schemas) is committed here
as the snapshot the types were generated from. Verified against the live
backend 2026-12-09: login, transition, settlement compute/approve, payment
batch/send/reverse, journal post/reverse, period close, config approve,
report-draft generate/sign-off/send, sync-health, audit, staff-users and
the ICS export all return 200/201 live; the Django suite passes
(72 tests in `tests/`, 2026-12-09).

## Backend gaps — closed 2026-12-09

The items below were backend gaps when this frontend was first built. The
Django backend now implements all of them, and this frontend wires them:

1. **Login endpoint — live.** `POST /api/v1/auth/login/` (session + JWT
   pair, lockout after 5 failures, MFA challenge when 2FA is enabled),
   plus `/logout/`, `/refresh/` (rotation + reuse detection) and
   `/mfa/enrol/` + `/mfa/verify/`.
2. **Staff endpoints — live.** Regions, seasons, crops, sites, stores,
   goods receipts, aggregations, sales, workplan items, meetings,
   approvals, audit (read-only) and sync-health are all registered and
   wired into the UI (see "What is built").
3. **Staff-user list endpoint — live.** `GET /api/v1/staff/staff-users/`
   (superuser / manage-users permission only). `/staff/accounts/` remains
   the chart of accounts.
4. **Transition/generate action endpoints — live.** `POST …/transition/`
   (guarded, maker-checker), `POST /staff/settlements/compute/` +
   `approve`, `POST /staff/payments/batch/` + `approve`/`send`/`reverse`,
   `POST /staff/journals/…/post/` + `reverse`,
   `POST /staff/accounting-periods/…/close/`,
   `POST /staff/config-versions/…/approve/`,
   `POST /staff/report-drafts/generate/` + `sign-off`/`send`, and the
   other §34.2 actions.
5. **JWT is enabled in the backend** — JWT first in
   `DEFAULT_AUTHENTICATION_CLASSES`, access 15 min / refresh 1 day with
   rotation + blacklist. This web app authenticates by session cookie; the
   JWT pair from login is held in memory only so `POST /auth/refresh/`
   can be exercised.
6. **CORS** — not needed in the default setup (same-origin proxy above).
   If you call Django directly from the browser, add `django-cors-headers`
   to the backend first.
7. **Still open (backend):**
   - **No journal-lines endpoint.** `JournalLineSerializer` exists but no
     `/staff/journal-lines/` route is registered, so lines cannot be added
     to a journal from this UI — a journal created here has no lines and
     cannot be posted (posting requires ≥1 line and balanced debit =
     credit). Post/Reverse are wired and will work once lines exist.
   - **Payment and report-draft creates validate server-filled fields.**
     `POST /staff/payments/` requires client-supplied `code` and
     `idempotency_key` even though the backend overwrites both; this UI
     sends placeholders. `POST /staff/report-drafts/` requires
     `prepared_by` even though the backend sets it — this UI creates
     drafts only via the generate action, which sets it server-side.
   - **New staff accounts have no password** until one is set in the
     Django admin (no set-password endpoint).
   - Live Daraja/SMS/AI credentials are not configured — providers run in
     mock mode by default; the Flutter app has not yet been run against
     the live backend (no Flutter SDK here).

## Layout

```text
src/
  app/
    login/page.tsx                 staff sign-in (email + password, MFA step)
    (app)/                         auth-guarded shell (sidebar + top bar)
      page.tsx                     PM cockpit
      calendar/page.tsx            month calendar + .ics download
      projects/page.tsx            workplan & Gantt
      reference/page.tsx           projects, regions, seasons, crops, sites
      inputs/stores/page.tsx       stores & goods receipts
      meetings|approvals|audit|sync-health
      payments/batches/page.tsx    payment batches
      projects/workplan/page.tsx   workplan items
      youths|groups|training|registers|land|inputs|forms|submissions|
      obligations|fieldwork|harvest|settlements|payments|accounting|
      reports|config|admin/users   resource pages
  components/
    Shell.tsx                      sidebar nav + top bar
    ResourcePage.tsx               generic list/create/detail page
                                   (lookups, guarded transitions, actions)
    ui.tsx                         toasts, tables, badges, states
  lib/
    api.ts                         fetch client (session + CSRF + Idempotency-Key,
                                   login/MFA/logout/refresh, transitions, actions)
    api-types.ts                   generated from openapi.yaml (do not edit)
    resources.ts                   resource catalogue (endpoint + columns + forms + actions)
    auth.tsx                       AuthProvider (staff only)
    mock.ts                        demo-mode data (labelled DEMO DATA)
    format.ts                      KES money, Africa/Nairobi dates
openapi.yaml                       backend OpenAPI snapshot (259 paths)
```
