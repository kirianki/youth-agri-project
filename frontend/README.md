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

- **Auth** — Django session auth via `GET /api/v1/auth/me/`; login page,
  auth guard on all staff routes, sign-out. Role/scope-aware UI only:
  hiding a button is never the control — the Django API enforces roles,
  scopes and maker-checker on every request (design §7, §33).
- **PM cockpit** (`/`) — live `GET /staff/dashboard/pm/`: overdue reports,
  tasks due this week, blocked tasks, open risks, next-report-due panel,
  upcoming events.
- **Calendar** (`/calendar`) — month grid from `/staff/calendar-events/`.
- **Workplan & Gantt** (`/projects`) — tasks + milestones on one timeline.
- **Resource pages** — youths, groups, training/TOT, registers, parcels,
  leases, plots, allocations, input catalogue, purchase orders,
  distributions, form definitions, submissions (review queue), obligations,
  field visits, issues, harvest lots, settlements, payments, chart of
  accounts, journals, budgets, tasks, milestones, risks, report drafts,
  config settings/versions. Each has search, status/region/season filters,
  pagination, create form, detail drawer with version-checked status
  change (PATCH) and soft delete. Creates send an `Idempotency-Key`.
- **M&E & donor reports** (`/reports`) — AI-assisted drafts with human
  sign-off; nothing is sent without a named sign-off.
- **Configuration** (`/config`) — versioned, effective-dated settings;
  transactions store rule snapshots.

## API types — generated, not hand-invented

`src/lib/api-types.ts` is generated from the backend's live OpenAPI
schema with openapi-typescript. Regenerate after any backend change:

```bash
# from the Django project:
python manage.py spectacular --file ../youth-agri-nextjs-frontend/openapi.yaml
cd ../youth-agri-nextjs-frontend
npm run gen:types
```

`openapi.yaml` (257 KB, 62 paths) is committed here as the snapshot the
types were generated from.

## Backend gaps — closed 2026-12-09 (update: the Django backend now implements them)

The items below were backend gaps when this frontend was built. The
backend completion work of 2026-12-09 closed all of them — the UI's
"not yet implemented" messages for them are now out of date and should
be removed on the next frontend pass (this README is updated; the UI
copy was not rebuilt):

1. **Login endpoint — now live.** `POST /api/v1/auth/login/` (session +
   JWT pair, lockout after 5 failures, MFA challenge when 2FA is
   enabled), plus `/logout/`, `/refresh/` (rotation + reuse detection)
   and `/mfa/enrol/` + `/mfa/verify/`.
2. **Staff endpoints — now live.** Regions, seasons, crops, sites,
   stores, goods receipts, aggregations, sales, workplan items,
   approvals, audit (read-only) and sync-health are all registered in
   `apps/core/urls.py`.
3. **Staff-user list endpoint — now live.** `GET /api/v1/staff/staff-users/`
   (superuser / manage-users permission only). `/staff/accounts/` remains
   the chart of accounts.
4. **Transition/generate action endpoints — now live.** `POST …/transition/`
   (guarded, maker-checker), `POST /staff/settlements/compute/`,
   `POST /staff/report-drafts/generate/` + `sign-off`/`send`, and the
   other §34.2 actions.
5. **JWT is enabled in the backend** — JWT first in
   `DEFAULT_AUTHENTICATION_CLASSES`, access 15 min / refresh 1 day with
   rotation + blacklist. This web app still uses session auth.
6. **CORS** — not needed in the default setup (same-origin proxy above).
   If you call Django directly from the browser, add `django-cors-headers`
   to the backend first.
7. **Still open (backend):** live Daraja/SMS/AI credentials are not
   configured — providers run in mock mode by default; the Flutter app
   has not yet been run against the live backend (no Flutter SDK here).

## Layout

```text
src/
  app/
    login/page.tsx                 staff sign-in
    (app)/                         auth-guarded shell (sidebar + top bar)
      page.tsx                     PM cockpit
      calendar/page.tsx            month calendar
      projects/page.tsx            workplan & Gantt
      youths|groups|training|registers|land|inputs|forms|submissions|
      obligations|fieldwork|harvest|settlements|payments|accounting|
      reports|config|admin/users   resource pages
  components/
    Shell.tsx                      sidebar nav + top bar
    ResourcePage.tsx               generic list/create/detail page
    ui.tsx                         toasts, tables, badges, states
  lib/
    api.ts                         fetch client (session + CSRF + Idempotency-Key)
    api-types.ts                   generated from openapi.yaml (do not edit)
    resources.ts                   resource catalogue (endpoint + columns + forms)
    auth.tsx                       AuthProvider (staff only)
    mock.ts                        demo-mode data (labelled DEMO DATA)
    format.ts                      KES money, Africa/Nairobi dates
openapi.yaml                       backend OpenAPI snapshot (62 paths)
```
