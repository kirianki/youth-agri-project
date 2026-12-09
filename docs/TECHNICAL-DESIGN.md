# Youth agriculture project — technical design

Version 2.0 technical specification, aligned to the v2.0 business design.
Audience: developers, technical lead, DevOps, QA, and the client technical reviewer.

Sections 1–27 are the architecture and design. Sections 28 onwards are the
implementation specification: the field-by-field data model, enumerations,
constraints, permission matrix, API catalogue, sync protocol, form and rules
schemas, settlement and accounting logic, jobs, screens, repository layout,
and test cases. A developer should be able to build from sections 28 onwards
without inventing structure. Where a value is a client policy choice it is
marked **config** and given a safe starting default in section 46.

## 1. Purpose and scope

Build one custom system to run a three-year, grant-funded youth agriculture
project in Kenya for a few thousand youths, from consultation to harvest sale
and final payment.

In scope:

- Consultation, training of trainers (TOT), and youth training
- Youth registration, eligibility, grouping (about 10 per group, configurable),
  and allocation by region
- Land identification, leasing, plot allocation, and lease payments
- Seeds and agricultural input procurement, stock, and distribution
- Configurable crop reporting by youths, with photo evidence, offline
- Field visits, crop monitoring, issues, and interventions
- Harvest collection, grading, aggregation, sale to a ready market, settlement
- Integrated double-entry accounting, budgets, procurement, and payments
- Full project management: workplan, calendar, tasks, milestones, risks,
  meetings, documents, reporting obligations, and closure
- AI-assisted reporting grounded only in system data, with human sign-off
- SMS/USSD fallback and notifications

Out of scope unless added later: a public portal for donors, landowners,
suppliers, or buyers; native iOS youth app; general-purpose HR/payroll beyond
project staff records needed for assignment and approvals.

## 2. User model — the governing rule

| Actor | System access |
|---|---|
| Project staff | Full back-office accounts (web) and staff field functions |
| Youths | Limited offline reporting app only; group or individual credential |
| Donors | No login; managed as records, receive signed-off reports |
| Landowners | No login; managed as records by staff |
| Suppliers | No login; managed as records by staff |
| Buyers / ready market | No login; managed as records by staff |
| Trainers / consultants | Staff account if project staff, otherwise a record |

Youth credentials can only: see their own assigned forms and due dates,
submit reports for their group/individual record, see submission status, and
receive messages. They cannot see other groups, finances, staff data, or
project management data.

## 3. Design principles

1. **One lifecycle record.** Every youth, group, plot, and season is traceable
   from registration to settlement. No parallel spreadsheets as source of truth.
2. **Policy is configuration, not code.** Crops, group size, reporting
   frequency, prices, splits, and eligibility are versioned settings.
3. **Offline first in the field.** Reporting and field capture must work with
   no signal and sync safely later.
4. **Money is exact.** All money is `Decimal`, double-entry must balance, and
   settled transactions are never silently rewritten.
5. **Maker-checker on money.** The person who creates a payment, settlement,
   or rule change cannot be its sole approver.
6. **Audit everything material.** Who, what, when, before, after, and why.
7. **Modular monolith.** One deployable backend with clear app boundaries;
   no microservices at this scale.
8. **AI drafts, humans decide.** AI may summarise system data; a named staff
   member approves before anything leaves the system.

## 4. Architecture

```text
React web (staff back office)
        |  HTTPS / JSON API
Flutter Android app (youth reporting + staff field capture, offline)
        |  HTTPS / JSON API, resumable media upload
        v
Django + Django REST Framework (modular monolith)
  |-- PostgreSQL (system of record)
  |-- Redis (cache, Celery broker, rate limits, locks)
  |-- Celery workers + Celery Beat (jobs, reminders, reports, sync checks)
  |-- Object storage, S3-compatible (photos, documents, exports)
  |-- M-Pesa Daraja (payments/payouts, callbacks)
  |-- SMS/USSD provider (notifications, fallback reporting)
  |-- AI provider (report drafting over approved, aggregated data only)
```

- API-first: web and mobile consume the same versioned API.
- Background work never blocks a request: exports, AI drafts, reminder
  sweeps, M-Pesa reconciliation, and large imports run in Celery.
- Files never live on the app server disk; use object storage with signed,
  expiring URLs.
- All timestamps stored in UTC, displayed in Africa/Nairobi. All dates that
  are business dates (planting, due date, lease start) stored as dates.

## 5. Technology stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12+, Django (current LTS) |
| API | Django REST Framework, OpenAPI via drf-spectacular |
| Database | PostgreSQL, Django ORM and migrations |
| Jobs / cache | Celery on Redis, Celery Beat for schedules |
| Web | React, types generated from the OpenAPI contract |
| Mobile | Flutter, Android first, offline-first local database |
| Files | S3-compatible object storage |
| Payments | M-Pesa Daraja |
| Messaging | SMS/USSD provider behind an internal adapter |
| Tests | pytest-django, factory fixtures, contract tests for sync |
| CI | Lint, type check where practical, tests, migration check |

Django admin is an operations tool only. It must never bypass approvals,
maker-checker, audit, or scope checks, and is disabled or IP-restricted in
production for non-superusers.

## 6. Backend structure

One Django app per bounded area. Views stay thin; business rules live in a
service layer; models hold invariants that must always hold.

```text
apps/
  accounts/      staff users, roles, scopes, youth credentials, devices
  config_rules/  settings, versions, rule snapshots, approvals
  people/        youths, groups, staff profiles, trainers, registers
  geography/     regions, counties/wards as configured, sites
  training/      consultation, TOT, cohorts, attendance, assessments
  land/          landowners, parcels, leases, plots, allocations
  inputs/        catalogue, procurement, stock, distribution
  seasons/       seasons, crops, crop calendars, growth stages
  forms/         form builder, versions, assignments, submissions
  fieldwork/     visits, observations, issues, interventions
  harvest/       collection, grading, aggregation, sale, settlement inputs
  accounting/    chart of accounts, journals, budgets, payments
  projects/      workplan, calendar, tasks, milestones, risks, meetings
  reporting/     obligations, indicators, exports, AI drafts, sign-off
  messaging/     SMS/USSD, notifications, templates, delivery log
  integrations/  M-Pesa, SMS/USSD, AI adapters, webhooks
  audit/         audit log, attachments, document register
  sync/          device sync, idempotency, conflict handling
```

Cross-app writes go through services, not by importing another app's views.
Shared primitives (money, audit mixin, soft-delete policy, scope checks) live
in a small `core` package.

## 7. Identity, roles, and scope

### 7.1 Staff accounts

- Custom user model from day one; email or staff number as login, strong
  password policy, optional two-factor authentication for finance/admin roles.
- Django groups/permissions for capability, plus scope checks for geography
  and project area. Permission alone is never enough: a regional officer with
  `change_youth` still only sees youths in assigned regions.
- Example roles (configurable): project manager, finance officer, accountant,
  field officer, agronomist, training coordinator, procurement officer,
  M&E officer, data clerk, system administrator, read-only auditor.
- Staff are project staff for the project period. Accounts have start/end
  dates; leaving staff are deactivated, never deleted, so audit history holds.
- Every list, detail, export, and report query passes through a scope filter.
  Tests must prove cross-region access is denied.

### 7.2 Youth credentials

- A youth credential belongs to either an individual youth or a group.
  Group credential submissions record which member submitted, if captured.
- Short PIN or one-time code plus a device-bound token. Staff can reset,
  suspend, or revoke a credential and revoke a device.
- Token scope is hard-limited to the youth reporting API namespace.
  A youth token must be rejected by every staff endpoint, by test.
- Rate-limit login attempts; lock after repeated failures; alert staff.

### 7.3 Registers without logins

Donors, landowners, suppliers, buyers, consultants, and partner organisations
are register records with contacts, documents, bank/M-Pesa details where
needed, and history. Sensitive payment details are encrypted at rest,
masked in the UI, and revealed only to authorised finance roles, with audit.

## 8. Core domain model

Identifiers: UUID primary keys, plus human-readable codes
(e.g. `YTH-000123`, `GRP-R01-014`, `PLOT-...`) generated by the system.
Soft-delete only where recovery matters; financial and audit records are
never deleted, only reversed or superseded.

Key entities and relationships:

- `Project`, `Region`, `Site` — geography and management scope.
- `Season`, `Crop`, `CropCalendar`, `GrowthStage` — what is grown, where, when.
- `Youth`, `Group`, `GroupMembership` (dated), `EligibilityCheck`, `Consent`.
- `Trainer`, `TrainingEvent`, `Cohort`, `Attendance`, `Assessment`.
- `Landowner`, `Parcel`, `Lease`, `Plot`, `PlotAllocation` (group/youth, season).
- `Supplier`, `PurchaseRequest`, `PurchaseOrder`, `GoodsReceipt`,
  `StockItem`, `StockMovement`, `InputDistribution`.
- `FormDefinition`, `FormVersion`, `FormAssignment`, `Submission`,
  `SubmissionAnswer`, `SubmissionMedia`.
- `FieldVisit`, `Observation`, `Issue`, `Intervention`.
- `HarvestLot`, `GradingResult`, `Aggregation`, `Sale`, `Buyer`.
- `Settlement`, `SettlementLine`, `PaymentInstruction`, `MpesaTransaction`.
- `Account`, `JournalEntry`, `JournalLine`, `Budget`, `BudgetLine`.
- `WorkplanItem`, `Milestone`, `Task`, `CalendarEvent`, `Risk`, `Meeting`,
  `ReportingObligation`, `Document`.
- `ConfigSetting`, `ConfigVersion`, `RuleSnapshot`, `ApprovalRequest`.
- `AuditLog`, `Notification`, `SyncDevice`, `SyncBatch`.

Invariants enforced in the database where possible: unique codes, positive
quantities, lease/plot overlap checks, membership dates not overlapping for
the same group role, journal lines balancing per entry, and one active
settlement per harvest lot unless reversed.

## 9. Lifecycle and state machines

Use explicit status fields with guarded transitions in services. Every
transition writes an audit record and, where relevant, a calendar/obligation
update. Illegal transitions return a clear API error, never a silent no-op.

- Youth: `registered -> screened -> eligible/ineligible -> trained ->
  grouped -> allocated -> active -> harvested -> settled -> exited`
- Group: `forming -> active -> suspended -> closed`
- Lease: `identified -> negotiated -> approved -> signed -> active ->
  expired/terminated`
- Input distribution: `planned -> approved -> issued -> acknowledged ->
  reconciled`
- Submission: `draft -> queued -> received -> accepted / queried ->
  resubmitted -> accepted`
- Harvest lot: `collected -> graded -> aggregated -> sold -> settled`
- Payment: `draft -> approved -> sent -> confirmed / failed -> reversed`
- Task: `todo -> in_progress -> blocked -> done / cancelled`
- Report obligation: `upcoming -> due -> overdue -> submitted -> accepted`

Gates are configurable: for example, inputs cannot be issued until training
is complete and a plot is allocated, unless an authorised override with a
recorded reason is used. Overrides are reported, not hidden.

## 10. Dynamic configuration and rules engine

Every open policy question is a setting, not a code branch. Examples:

- Crop per region/season; group size; eligibility criteria; training required
- Who signs and who pays the lease; lease rate basis
- Inputs as grant, loan, or deduction from harvest proceeds
- Reporting frequency and form per crop/growth stage
- Buyer, price basis, grading rules, moisture/quality deductions
- Harvest split between youth/group, project, and any recovery
- Payment method, minimum payout, payment timing, approval thresholds

Resolution order: project default, then region, then season/crop, then group
exception. The UI always shows the effective value and where it came from.

Rules for change:

- Settings are versioned and effective-dated. A change applies from its
  effective date; it never rewrites settled history.
- Each material transaction stores a rule snapshot: the exact values and
  formula version used, so any payment can be re-explained years later.
- Formulas are stored as an expression tree and evaluated by a safe
  evaluator. Never use Python `eval()` on stored or user-supplied text.
- Material rule changes need maker-checker approval and a reason.
- Not configurable, by design: double-entry must balance, audit trail,
  maker-checker on money, and no retroactive change to settled records.

Ship with sensible starting templates so the client workshop picks starting
values and approvers; it does not block the build.

## 11. Form builder and youth reporting app

This is the Kobo-like capability, built into this system so submissions land
directly on the youth/group/plot/season record.

### 11.1 Form builder (staff web)

- Question types: text, number, decimal, single choice, multiple choice,
  date, photo, GPS point, signature, barcode/QR scan, calculated field.
- Validation: required, range, pattern, cross-field rules, photo required
  for specified questions, GPS accuracy threshold (configurable).
- Skip logic and relevance rules; sections and repeat groups where needed.
- English and Kiswahili labels; help text and example photos per question.
- Versioned forms: publishing creates a new immutable version. Devices keep
  submitting against the version they downloaded; the server accepts known
  versions and maps answers by stable question keys.
- Assignment by region, crop, growth stage, group, or individual, with a
  schedule (see section 12). Test/preview mode before publishing.

### 11.2 Youth app (Flutter, offline first)

- Sign in as group or individual; the app shows only that credential's
  forms, due dates, and submission statuses.
- Download assigned forms and reference data when online; complete fully
  offline; save drafts automatically; queue submissions for sync.
- Capture text answers and photo evidence; compress photos on device,
  keep originals until the server confirms receipt.
- Clear states per submission: draft, waiting to send, sent, accepted,
  queried (with the staff question shown in plain language).
- Low-end Android support, small install size, works on intermittent 2G/3G,
  large touch targets, Kiswahili/English toggle.
- Staff field mode in the same app or a staff build: visits, attendance,
  input issue acknowledgement, harvest collection, with staff login and scope.

### 11.3 SMS/USSD fallback

For youths without smartphones: due-date reminders by SMS, and a short
USSD/SMS coded report for the minimum crop-status fields. Fallback reports
create the same `Submission` record, marked with their channel, so reporting
completeness is measured in one place.

## 12. Reporting schedule and obligations

Frequency is configuration, never assumed weekly: daily, weekly, fortnightly,
monthly, per growth stage, or custom dates — set per region, crop, form,
group, or individual.

- The scheduler generates obligations ahead of time: who owes what form,
  for which plot/season, due when, with grace period and escalation steps.
- Reminders go out before the due date; overdue items escalate to the field
  officer, then the project manager, on configurable timers (Celery Beat).
- Completeness dashboards show expected vs received vs accepted, by region,
  crop, group, and period. Late, missing, and queried are distinct states.
- Donor and management reports are obligations too, with owners and due
  dates, so the project manager sees every next report due in one place.

## 13. Offline sync design

- Each device has a registered identity; each submission has a client-generated
  UUID. The server is idempotent: re-sending the same UUID never duplicates.
- Sync is store-and-forward: answers first (small), media second (resumable,
  chunked, checksum-verified). A submission is `received` only when its
  required media are confirmed, or flagged `received_media_pending`.
- Reference data (forms, assigned plots, choice lists) syncs down with a
  version stamp; the app shows how stale its data is.
- Conflict policy: submissions are append-only, so conflicts are rare.
  Editable records use optimistic locking (`version` field); the server
  rejects stale writes with the current version for staff to resolve.
  Last-write-wins is forbidden for money, stock, and approvals.
- Device clock is never trusted for business dates. Store device time,
  server receipt time, and the reported observation date separately.
- Sync health view for staff: devices not seen, queued submissions, failed
  media, by region and field officer.

## 14. Project management

Full project management is a first-class module, not a side spreadsheet.

- **Workplan and Gantt:** phases, activities, dependencies, owners, planned
  vs actual dates, percent complete, tied to seasons and gates.
- **One project calendar:** trainings, planting windows, input distributions,
  field visits, lease renewals, harvest/collection days, payment runs,
  meetings, donor deadlines, and report due dates. Filter by region, owner,
  type. Exportable (iCal) for staff calendars.
- **Next-due panel:** the project manager's home view — next report due,
  overdue obligations, tasks due this week, blocked items, approvals waiting,
  leases expiring, stock below threshold, payments failed.
- **Tasks and assignments:** owner, due date, priority, checklist, comments,
  attachments, escalation when overdue.
- **Milestones and gates:** dated, with evidence required to close.
- **Risks and issues:** register with owner, likelihood/impact, mitigation,
  review date; issues linked to the youth/group/plot they affect.
- **Meetings and decisions:** agenda, minutes, action items that become tasks.
- **Documents:** versioned document register with access scope and retention.
- **Budget vs actual:** from accounting (section 16), by activity and region.
- **Closure:** end-of-project checklist, asset/input reconciliation, final
  reports, data export and archive.

## 15. Land, inputs, and harvest operations

- **Land:** parcel record with location/GPS polygon where available, owner,
  size, water/soil notes, photos, lease terms, rent schedule, documents.
  Plot allocation checks total allocated area does not exceed parcel area.
- **Inputs:** catalogue with units and pack sizes; procurement with quotations
  and approvals; stock by store with movements for every receipt, issue,
  transfer, loss, and return; distribution to group/youth with acknowledgement
  (signature, PIN, or photo). Stock can never go negative without an
  authorised, audited override.
- **Harvest:** collection by group/plot with weight, moisture, grade, photos,
  and receipt; aggregation into lots; sale to buyer with price from config;
  deductions and splits computed by the settlement engine with a rule snapshot;
  every youth/group can be shown a plain-language statement.

## 16. Integrated accounting

- Double-entry ledger: chart of accounts, journals, journal lines in
  `Decimal`, currency KES by default (configurable), periods with open/close.
- Operational events post journals through services: grant receipt, lease
  payment, input purchase and issue, harvest sale, deduction recovery,
  youth payout, staff project costs. Manual journals need approval.
- Every journal links to its source document (lease, purchase order, sale,
  settlement) and carries region, season, activity, and donor/fund dimensions
  for grant reporting.
- Budgets by activity, region, and period; commitment tracking from purchase
  orders; budget-vs-actual and burn-rate views; overspend warnings with
  configurable thresholds and approval to exceed.
- Bank and M-Pesa reconciliation: import statements, auto-match by reference
  and amount, manual match queue, unmatched items aged and reported.
- Period close locks posting; corrections are reversing entries in an open
  period. Trial balance, income/expenditure, and donor financial reports
  export to PDF and spreadsheet.
- Segregation of duties: requester, approver, payer, and reconciler are
  separate where staffing allows; the system enforces configured conflicts.

## 17. Settlement and M-Pesa payments

- Settlement engine inputs: graded weight, price rule, deductions (inputs,
  lease share, transport, other configured items), and split rule — all from
  the rule snapshot. Rounding rules are explicit and tested to the cent;
  residual rounding is allocated by a stated rule, never lost.
- Output: a settlement statement per youth/group showing gross, each
  deduction, and net payable, in plain language, printable and by SMS summary.
- Payment instructions are batched, approved (maker-checker), then sent via
  M-Pesa Daraja (B2C) or recorded as bank/cash where configured.
- Daraja callbacks are verified, stored raw, and processed idempotently.
  Failed payments retry on a schedule, then fall to a manual queue with the
  failure reason. No payment is marked paid without a confirmed callback or
  an authorised manual confirmation with evidence.
- Duplicate-payment guard: one active payment per settlement line; re-issue
  requires reversal of the first.

## 18. AI-assisted reporting

- AI drafts narrative reports (donor, management, region, season) from
  system data only: indicators, completeness, finances, risks, and approved
  field summaries. Numbers in the draft are inserted by the system from
  queries, not generated by the model.
- The model receives aggregated, minimised data. Personal data of youths is
  excluded unless a report explicitly requires it and access is authorised.
- Every draft shows its source figures and period; a named staff member
  edits and signs off. Nothing is sent to a donor automatically.
- Prompts, model version, inputs, draft, edits, and approver are logged so a
  report can be audited and reproduced.
- If the AI provider is unavailable, reporting still works with templates.

## 19. API design

- Versioned REST API under `/api/v1/`, OpenAPI published from drf-spectacular.
  Web and mobile types are generated from that contract; contract changes are
  reviewed in CI.
- Separate namespaces and auth scopes: `/api/v1/staff/...`,
  `/api/v1/youth/...`, `/api/v1/sync/...`, `/api/v1/webhooks/...`.
- Consistent errors: machine code, human message, field errors. Pagination,
  filtering, and ordering are standardised. Idempotency keys on creates that
  move money or stock and on all sync submissions.
- Rate limits per user/device; webhook endpoints verify signatures and store
  raw payloads before processing.
- Exports run as jobs and return a signed download link when ready; large
  lists are never rendered synchronously.

## 20. Security, privacy, and audit

- HTTPS everywhere, HSTS, secure cookies, CSRF protection on web, token auth
  with short-lived access tokens and rotating refresh tokens for mobile.
- Encryption at rest for database and object storage; field-level encryption
  for payment details and national ID numbers; secrets in a secret manager,
  never in code or the repo.
- Kenya Data Protection Act alignment: lawful basis and consent records for
  youths, data minimisation, purpose limitation, retention schedule,
  subject-access and correction process, breach response procedure.
- Photos may contain location data: strip or restrict EXIF by policy, and
  serve media only through signed, expiring, scope-checked URLs.
- Audit log is append-only: actor, action, entity, before/after, reason,
  IP/device, timestamp. Finance, config, approvals, exports, and viewing of
  sensitive fields are audited. Auditors get read-only access.
- Backups: automated daily database backups with point-in-time recovery,
  object-storage versioning, and a tested restore at least quarterly.
  A backup that has never been restored is treated as no backup.

## 21. Deployment and operations

- Environments: development, staging (production-like, anonymised data),
  production. Migrations run as a release step, backward-compatible where
  possible so deploys do not need downtime.
- Containerised app, worker, and beat processes behind a reverse proxy;
  managed PostgreSQL and Redis where available; infrastructure defined in code.
- Observability: structured logs with request IDs, error tracking, uptime and
  job-queue alerts, M-Pesa callback failure alerts, sync backlog alerts,
  disk/storage and backup-success monitoring.
- Feature flags for risky or seasonal features. Release notes per version.
- Support runbook: password/PIN reset, device revocation, stuck sync,
  failed payment, period close, restore procedure, escalation contacts.

## 22. Scale and performance targets

Design for a few thousand youths, hundreds of groups, and three years of
seasons — modest data volume, high trust requirements.

- Staff list/detail pages respond in under 2 seconds on normal connections.
- A youth submission (answers only) syncs in seconds on 3G; photos upload
  resumably in the background.
- Reports over a full season complete as background jobs within minutes.
- Database indexes on scope, status, due date, season, group, and plot for
  every dashboard and obligation query. No N+1 queries in list endpoints.
- Load-test the sync endpoint for peak reporting days (many groups submitting
  after a reminder) before each season starts.

## 23. Testing and quality

- Unit tests for rules engine, settlement maths, ledger balancing, and
  state-machine guards — these are the highest-risk areas.
- API tests for scope enforcement: staff cannot cross regions; youth tokens
  cannot reach staff endpoints; registers have no login path.
- Sync contract tests: duplicate submission, partial media, stale form
  version, device clock skew, interrupted upload.
- M-Pesa tests with sandbox and recorded callbacks, including duplicates,
  failures, and out-of-order callbacks.
- End-to-end tests for the golden path: register youth, train, group,
  allocate plot, issue inputs, submit report offline, harvest, settle, pay.
- Accessibility and language checks for web and youth app; test on low-end
  Android devices actually used in the field.

## 24. Data migration and onboarding

- Import templates (spreadsheet) for youths, groups, landowners, suppliers,
  opening stock, and opening balances, with validation reports before commit.
- Duplicate detection on phone number, national ID where provided, and name
  plus region; staff resolve duplicates, the system never auto-merges people.
- Training data and a sandbox season so staff and youths can practise before
  the first real reporting cycle.

## 25. Phased delivery

| Phase | Delivers |
|---|---|
| 1. Foundation | Staff accounts/roles/scopes, config, registers, geography, seasons, project calendar, tasks, documents, audit |
| 2. People and training | Youth registration, eligibility, groups, consultation/TOT/training, attendance |
| 3. Land and inputs | Landowners, leases, plots, procurement, stock, distribution |
| 4. Youth reporting | Form builder, youth app offline sync, obligations, reminders, field visits |
| 5. Money | Accounting, budgets, harvest, grading, sale, settlement, M-Pesa |
| 6. Reporting | Indicators, donor reports, AI drafts with sign-off, exports, closure tools |

Each phase is usable on its own and timed, where possible, ahead of the
planting calendar so no season waits on software.

## 26. Decisions to confirm at scoping

These do not block the build; they set starting configuration and templates:

1. Regions, crops per region, and season dates for year one.
2. Group size and whether plots are per group, per youth, or both.
3. Lease signer/payer and rent basis; input recovery model.
4. Reporting forms and frequency per crop/growth stage.
5. Buyer/ready-market terms, price basis, grading and deduction rules.
6. Harvest split and payment method/timing; approval thresholds.
7. SMS/USSD provider and M-Pesa Daraja account readiness.
8. Hosting location, data-retention period, and who supports the system
   after year one.

## 27. Acceptance criteria (summary)

- A youth can be traced from registration to settlement in one record.
- Only staff hold back-office accounts; youth access is reporting-only;
  donors, landowners, suppliers, and buyers have no login.
- Youths submit configurable forms offline with photo evidence, as a group
  or individual, at whatever frequency the project sets.
- The project manager sees the calendar, next report due, overdue items,
  tasks, risks, budget vs actual, and approvals waiting, in one place.
- Changing a policy setting changes future behaviour only, with approval,
  versioning, and a rule snapshot on every affected transaction.
- The ledger balances, settlements reconcile to payments, and every material
  action is auditable.
- AI-drafted reports cite system figures and require human sign-off.

---

## 28. Implementation conventions (apply to every model)

### 28.1 Base model

Every domain model inherits `core.models.BaseModel` unless stated otherwise:

| Field | Type | Rules |
|---|---|---|
| `id` | UUID, PK | `uuid4`, generated server-side; client UUIDs only for sync (28.6) |
| `created_at` | timestamptz | auto, UTC, indexed where listed |
| `updated_at` | timestamptz | auto on save |
| `created_by` | FK `accounts.StaffUser`, nullable | null only for system/import rows |
| `updated_by` | FK `accounts.StaffUser`, nullable | set by service layer, never by client payload |
| `version` | positive int, default 1 | optimistic locking; increment on every update |
| `is_deleted` | bool, default false | soft delete; default manager excludes deleted |
| `deleted_at`, `deleted_by` | timestamptz / FK, nullable | required together when `is_deleted` |

Exceptions: `AuditLog`, `JournalEntry`, `JournalLine`, `StockMovement`,
`MpesaTransaction`, `SyncBatch` and submitted `Submission` rows are
append-only — no soft delete, no update of business fields (status fields
only, through services).

### 28.2 Types and naming

- Money: `DecimalField(max_digits=14, decimal_places=2)`, KES unless a
  `currency` field says otherwise. Never `float` for money, weight used in
  settlement, price, or rates. Quantities: `Decimal(12,3)`; area:
  `Decimal(10,4)` plus a `unit` (`acre`/`hectare`, **config** display unit,
  store hectares internally — see 30.4).
- Rates/percentages: `Decimal(7,4)` stored as a fraction (`0.1000` = 10%),
  named `*_rate`. Percentages shown in UI are derived.
- Phone numbers: store E.164 (`+2547...`), validate on save, display local.
- National ID, payment account numbers: encrypted field (section 20), plus a
  `*_last4` plain field for masked display and duplicate checks via a keyed
  hash field `*_hash` (HMAC, unique where stated). Never index plaintext.
- Names: models `PascalCase` singular, tables `app_model` (Django default),
  fields `snake_case`, FKs named for the role (`approved_by`, not `user2`),
  booleans `is_*`/`has_*`, dates `*_date`, timestamps `*_at`.
- Human codes: `code` field, unique, generated in service layer inside the
  creating transaction using a per-type sequence table (`core.CodeSequence`:
  `prefix`, `next_value`, row-locked). Formats: `YTH-000123`,
  `GRP-<region_code>-014`, `PLT-000456`, `LSE-000078`, `HVT-000901`,
  `STL-000234`, `PAY-000567`, `FRM-<slug>-v3`. Codes are never reused.

### 28.3 Dates, status, and scope

- Business dates are `DateField`; instants are `DateTimeField` (UTC stored,
  Africa/Nairobi displayed). Never derive a business date from a device clock.
- Every status field is a `TextChoices` enum (section 31), `db_index=True`,
  changed only through a service transition function that checks the allowed
  map, writes audit, and fires side effects (obligations, calendar, journals).
  Direct `obj.status = ...; obj.save()` outside services is a review blocker.
- Scope: any model reachable from a region carries `region` FK directly
  (denormalised) so scope filtering is one indexed join, not a chain.
  Services set it from the parent at creation; it is immutable thereafter.
- `season` FK likewise denormalised onto operational rows (allocation,
  distribution, submission, harvest, settlement) for reporting.

### 28.4 Service layer pattern

```text
apps/<app>/
  models.py        invariants + constraints only
  enums.py         TextChoices
  services.py      all writes: create_*, transition_*, approve_*
  selectors.py     all scoped reads: list_*(user, filters), get_*(user, id)
  serializers.py   input validation + output shape (no business rules)
  views.py         thin: auth, scope, call service/selector, respond
  tasks.py         Celery tasks (idempotent, section 40)
  tests/           test_services.py, test_api_scope.py, test_transitions.py
```

Write path: view → serializer validates shape → service checks permission,
scope, state guard, config → one DB transaction writes row(s) + audit +
outbox event. Read path: selector applies scope filter first, always.
Cross-app effects go through services or the outbox (28.5), never signals
for money/stock (signals are untestable ordering); signals allowed only for
cache invalidation.

### 28.5 Transactional outbox

`core.OutboxEvent(id, event_type, aggregate_type, aggregate_id, payload
JSONB, created_at, processed_at, attempts, last_error)`. Services insert the
event in the same transaction as the business write; a Celery relay publishes
to handlers (notifications, journal posting requests, dashboard refresh).
Handlers are idempotent on `event_type + aggregate_id + version`.

### 28.6 Client-generated IDs (sync only)

Youth/staff mobile creates `Submission`, `FieldVisit` drafts and media with
client UUIDs. Server accepts the UUID as PK for those rows only, after
checking it does not collide with a different owner (section 35). All other
PKs are server-generated.

## 29. Entity map

```mermaid
erDiagram
  PROJECT ||--o{ REGION : has
  REGION ||--o{ SITE : has
  PROJECT ||--o{ SEASON : runs
  SEASON ||--o{ SEASON_CROP : plants
  CROP ||--o{ SEASON_CROP : in
  REGION ||--o{ GROUP : contains
  GROUP ||--o{ GROUP_MEMBERSHIP : has
  YOUTH ||--o{ GROUP_MEMBERSHIP : joins
  LANDOWNER ||--o{ PARCEL : owns
  PARCEL ||--o{ LEASE : leased_by
  PARCEL ||--o{ PLOT : split_into
  PLOT ||--o{ PLOT_ALLOCATION : allocated
  GROUP ||--o{ PLOT_ALLOCATION : receives
  SEASON ||--o{ PLOT_ALLOCATION : for
  SUPPLIER ||--o{ PURCHASE_ORDER : supplies
  PURCHASE_ORDER ||--o{ GOODS_RECEIPT : received_as
  STOCK_ITEM ||--o{ STOCK_MOVEMENT : moves
  GROUP ||--o{ INPUT_DISTRIBUTION : receives
  FORM_DEFINITION ||--o{ FORM_VERSION : versions
  FORM_VERSION ||--o{ FORM_ASSIGNMENT : assigned
  FORM_ASSIGNMENT ||--o{ REPORTING_OBLIGATION : generates
  REPORTING_OBLIGATION ||--o| SUBMISSION : fulfilled_by
  GROUP ||--o{ SUBMISSION : submits
  PLOT_ALLOCATION ||--o{ HARVEST_LOT : yields
  HARVEST_LOT ||--o{ SETTLEMENT : settled_by
  SETTLEMENT ||--o{ SETTLEMENT_LINE : lines
  SETTLEMENT_LINE ||--o| PAYMENT_INSTRUCTION : paid_by
  JOURNAL_ENTRY ||--o{ JOURNAL_LINE : lines
  ACCOUNT ||--o{ JOURNAL_LINE : posted_to
  WORKPLAN_ITEM ||--o{ TASK : breaks_into
  REPORTING_OBLIGATION }o--|| CALENDAR_EVENT : shown_on
```

Reading rule for developers: if a row can affect money, stock, eligibility,
or a donor figure, it must trace to `season + region + (group or youth) +
plot_allocation` where applicable. If your new model cannot be traced,
stop and redesign before writing the migration.

## 30. Detailed data model

Notation: `FK→X` foreign key, `UQ` unique, `IDX` indexed, `?` nullable,
`ENC` encrypted at rest. Base fields (28.1) are on every model and not
repeated. `on_delete` is `PROTECT` for all business FKs; `CASCADE` only for
pure child rows (lines, answers) and `SET_NULL` only where marked `?`.

### 30.1 Accounts, geography, configuration

**`accounts.StaffUser`** (custom user): `email` UQ, `staff_number` UQ?,
`first_name`, `last_name`, `phone_e164`, `password` (Django hasher),
`is_active`, `is_staff` (admin gate), `two_factor_enabled`,
`employment_start_date`, `employment_end_date?`, `job_title`,
`default_region FK→Region?`, `last_login_at?`, `failed_login_count`,
`locked_until?`. M2M `groups` (roles), `assigned_regions` via
**`accounts.StaffRegionScope`** (`staff FK`, `region FK`, `scope_level`
enum: `view|operate|approve`, UQ pair).

**`accounts.YouthCredential`**: `owner_type` enum `individual|group`,
`youth FK→Youth?`, `group FK→Group?` (exactly one set — check constraint),
`username` UQ (phone or group code), `pin_hash`, `status` enum
`active|suspended|revoked`, `failed_attempts`, `locked_until?`,
`last_used_at?`, `issued_by FK→StaffUser`, `revoked_at?`, `revoked_by?`.
**`accounts.Device`**: `credential FK?`, `staff FK?` (exactly one),
`device_uuid` UQ, `platform`, `app_version`, `push_token?`, `last_seen_at?`,
`is_revoked`. **`accounts.RefreshTokenFamily`**: standard rotating-token
bookkeeping (`user/credential`, `family_id`, `revoked_at?`).

**`geography.Project`**: `name`, `code` UQ, `start_date`, `end_date`,
`status`, `default_currency` (KES), `timezone` (Africa/Nairobi).
**`geography.Region`**: `project FK`, `name`, `code` UQ per project,
`county`, `is_active`. **`geography.Site`**: `region FK`, `name`,
`site_type` enum `training|store|collection|office|other`, `gps_lat/lng?`,
`address?`, `is_active`.

**`config_rules.ConfigSetting`**: `key` (dotted, e.g.
`inputs.recovery_mode`), `value_type` enum
`int|decimal|bool|string|enum|formula|json`, `description`,
`is_material` bool (needs maker-checker), `allowed_scopes` JSONB.
**`config_rules.ConfigVersion`**: `setting FK`, `scope_type` enum
`project|region|season_crop|group`, `region FK?`, `season_crop FK?`,
`group FK?`, `value JSONB`, `effective_from` date, `effective_to?` date,
`status` enum `draft|pending_approval|approved|superseded|rejected`,
`reason` text, `created_by`, `approved_by?`, `approved_at?`.
Constraint: no overlapping approved versions for same setting+scope+period
(exclusion constraint on date range).
**`config_rules.RuleSnapshot`**: `context_type`, `context_id`, `resolved`
JSONB (key → value + source scope + version id), `formula_versions` JSONB,
`created_at`. Immutable; FK from settlement, distribution, lease payment.
**`config_rules.ApprovalRequest`**: generic maker-checker —
`subject_type`, `subject_id`, `action`, `payload JSONB`, `requested_by`,
`requested_at`, `status` enum `pending|approved|rejected|expired`,
`decided_by?`, `decided_at?`, `decision_reason?`. Check:
`decided_by != requested_by` when action is material.

### 30.2 People: youths, groups, registers, training

**`people.Youth`**: `code` UQ, `region FK` IDX, `first_name`, `last_name`,
`phone_e164` IDX, `alt_phone?`, `date_of_birth?`, `gender?` (**config**
options), `national_id ENC?` + `national_id_hash?` UQ where present,
`village?`, `ward?`, `gps_lat/lng?`, `preferred_language` enum `en|sw`,
`has_smartphone` bool, `mpesa_phone_e164?`, `status` enum (31),
`registered_on` date, `exit_reason?`, `exited_on?`, `notes?`.
**`people.EligibilityCheck`**: `youth FK`, `criterion_key`, `result` enum
`pass|fail|waived`, `evidence_note?`, `checked_by`, `checked_at`,
`waiver_approved_by?` (required if waived).
**`people.Consent`**: `youth FK`, `consent_type` enum
`participation|data_processing|photo|messaging`, `given` bool, `given_at`,
`method` enum `signed_form|in_app|witnessed`, `document FK→Document?`,
`withdrawn_at?`.
**`people.Group`**: `code` UQ, `region FK` IDX, `name`, `status` enum,
`formed_on`, `closed_on?`, `target_size` int (**config** default),
`meeting_point?`, `notes?`.
**`people.GroupMembership`**: `group FK`, `youth FK`, `role` enum
`member|chair|secretary|treasurer`, `joined_on`, `left_on?`,
`is_active` derived. Constraints: one active membership per youth per
season-scope (**config**: allow multi-group or not, default one active);
one active chair/secretary/treasurer per group (partial UQ).
**`people.RegisterParty`** (donor/landowner/supplier/buyer/consultant/
partner — one table, typed): `party_type` enum, `name`, `code` UQ,
`contact_person?`, `phone_e164?`, `email?`, `address?`, `region FK?`,
`tax_pin ENC?`, `payment_method` enum `mpesa|bank|cash|none`,
`payment_phone ENC?`, `bank_name?`, `bank_account ENC?`,
`payment_last4?`, `is_active`, `notes?`. No password field exists — by
design there is no login path. Type-specific fields live in child tables
only where needed (e.g. `land.LandownerProfile`: `party FK` 1-1,
`id_document FK?`, `next_of_kin?`).

**`training.ConsultationEvent`**: `region FK`, `title`, `held_on`,
`venue`, `facilitator FK→RegisterParty? / staff FK?`, `attendance_count`,
`summary`, `document FK?`.
**`training.TrainingEvent`**: `training_type` enum
`tot|youth|refresher|other`, `region FK`, `site FK?`, `title`,
`starts_on`, `ends_on`, `trainer_staff FK?`, `trainer_party FK?`,
`cohort_label?`, `status` enum `planned|ongoing|completed|cancelled`,
`capacity?`. **`training.Attendance`**: `event FK`, `youth FK?`,
`staff FK?`, `party FK?` (exactly one), `present` bool, `recorded_by`,
UQ(event, person). **`training.Assessment`**: `event FK?`, `youth FK`,
`score Decimal?`, `result` enum `pass|fail|not_assessed`, `assessor FK`,
`assessed_on`. Training completion for gates = latest `pass` assessment or
attendance rule, per **config** `training.completion_rule`.

### 30.3 Seasons, crops, land

**`seasons.Crop`**: `name`, `code` UQ, `unit` (kg/bag/etc.), `is_active`.
**`seasons.Season`**: `project FK`, `name` (e.g. 2027 Long Rains),
`starts_on`, `ends_on`, `status` enum `planned|active|closed`.
**`seasons.SeasonCrop`**: `season FK`, `crop FK`, `region FK`,
`planting_window_start/end` dates, `expected_harvest_start/end` dates,
UQ(season, crop, region). This row is the `season_crop` config scope.
**`seasons.GrowthStage`**: `crop FK`, `name`, `sequence` int,
`typical_days_from_planting?`, UQ(crop, sequence).
**`seasons.CropCalendarEntry`**: `season_crop FK`, `growth_stage FK`,
`expected_start`, `expected_end`, `guidance_text_en/sw?`.

**`land.Parcel`**: `code` UQ, `region FK`, `landowner FK→RegisterParty`,
`name?`, `area_ha Decimal`, `gps_lat/lng?`, `boundary_geojson JSONB?`,
`water_access?`, `soil_notes?`, `status` enum
`identified|available|leased|unavailable`.
**`land.Lease`**: `code` UQ, `parcel FK`, `season FK?`, `signer_type` enum
`project|group|youth` (**config**), `payer_type` enum same,
`group FK?`, `rent_basis` enum `per_acre|per_hectare|flat`,
`rent_rate Decimal`, `total_rent Decimal` (computed, snapshot),
`starts_on`, `ends_on`, `status` enum (31), `signed_document FK?`,
`approved_by?`, `rule_snapshot FK?`.
**`land.LeasePaymentSchedule`**: `lease FK`, `due_date`, `amount`,
`status` enum `scheduled|due|paid|overdue|waived`, `paid_via FK→Payment?`.
**`land.Plot`**: `code` UQ, `parcel FK`, `region FK`, `area_ha Decimal`,
`gps_lat/lng?`, `status` enum `available|allocated|fallow|retired`.
Check: sum of active plot areas per parcel ≤ parcel area (service +
deferred constraint trigger or validated transaction with parcel row lock).
**`land.PlotAllocation`**: `plot FK`, `season_crop FK`, `region FK`,
`group FK?`, `youth FK?` (exactly one, **config** allocation mode),
`allocated_area_ha`, `allocated_on`, `released_on?`, `status` enum
`active|released|completed`, UQ partial: one active allocation per plot
per season. This is the anchor row for inputs, reports, and harvest.

### 30.4 Inputs, procurement, stock

**`inputs.InputItem`** (catalogue): `code` UQ, `name`, `category` enum
`seed|fertiliser|pesticide|tool|other`, `unit`, `pack_size Decimal?`,
`crop FK?`, `is_active`. **`inputs.Store`**: `site FK`, `region FK`,
`name`, `storekeeper FK→StaffUser?`.
**`inputs.PurchaseRequest`**: `code` UQ, `region FK`, `requested_by`,
`needed_by` date, `justification`, `status` enum
`draft|pending_approval|approved|rejected|ordered|cancelled`,
`estimated_total Decimal`. Lines: **`PurchaseRequestLine`** (`request FK`,
`item FK`, `quantity`, `estimated_unit_price`).
**`inputs.Quotation`**: `request FK`, `supplier FK→RegisterParty`,
`quoted_total`, `valid_until`, `document FK?`, `is_selected`.
**`inputs.PurchaseOrder`**: `code` UQ, `request FK?`, `supplier FK`,
`region FK`, `ordered_on`, `expected_on?`, `total_amount`, `status` enum
`draft|approved|sent|partially_received|received|cancelled`,
`approved_by?`. Lines mirror request lines with agreed prices.
**`inputs.GoodsReceipt`**: `order FK`, `store FK`, `received_on`,
`received_by`, `delivery_note_ref?`, `status`. Lines: `item FK`,
`quantity_received`, `batch_no?`, `expiry_date?`.
**`inputs.StockBalance`**: `store FK`, `item FK`, `batch_no` (default
empty), `quantity_on_hand Decimal`, UQ(store,item,batch). Maintained only
by stock service inside the movement transaction; row-locked on change.
**`inputs.StockMovement`** (append-only): `store FK`, `item FK`,
`batch_no`, `movement_type` enum
`receipt|issue|transfer_out|transfer_in|return|loss|adjustment`,
`quantity` signed Decimal, `unit_cost Decimal?`, `source_type`,
`source_id`, `moved_at`, `moved_by`, `reason?` (required for
loss/adjustment). Check: balance never negative unless audited override
flag `override_approved_by` set.
**`inputs.InputDistribution`**: `code` UQ, `region FK`, `season_crop FK`,
`plot_allocation FK`, `group FK?`, `youth FK?`, `store FK`,
`planned_on?`, `issued_on?`, `issued_by?`, `status` enum (31),
`recovery_mode` enum `grant|loan|deduction` (from config snapshot),
`rule_snapshot FK`, `acknowledged_by_name?`, `acknowledgement_method?`
enum `signature|pin|photo`, `acknowledged_at?`.
Lines: **`InputDistributionLine`** (`distribution FK`, `item FK`,
`quantity`, `unit_cost`, `total_cost` computed). Issue posts stock
movements + journal (39) in one transaction.

### 30.5 Forms, submissions, obligations, sync

**`forms.FormDefinition`**: `slug` UQ, `title_en`, `title_sw?`,
`purpose` enum `crop_report|field_visit|attendance|harvest|other`,
`owner_role`, `is_active`.
**`forms.FormVersion`**: `definition FK`, `version_no` int,
`schema JSONB` (section 36), `status` enum `draft|published|retired`,
`published_at?`, `published_by?`, UQ(definition, version_no).
Published versions are immutable; edits create a new version.
**`forms.FormAssignment`**: `form_version FK` (or definition + "latest
published" flag), `scope_type` enum `region|season_crop|group|youth`,
`region/season_crop/group/youth FK?` (exactly one), `starts_on`,
`ends_on?`, `schedule_rule JSONB` (section 36: frequency type,
interval, anchor date or growth stage, grace days, reminder offsets),
`is_active`.
**`forms.ReportingObligation`**: `assignment FK`, `group FK?`,
`youth FK?`, `plot_allocation FK?`, `season_crop FK?`, `region FK`,
`due_date` date IDX, `grace_until` date, `status` enum (31),
`submission FK?` (fulfilling), `reminder_count`, `escalated_to FK?`,
UQ(assignment, owner, due_date) — regeneration is idempotent.
**`forms.Submission`**: `id` client UUID allowed, `form_version FK`,
`obligation FK?`, `group FK?`, `youth FK?`, `plot_allocation FK?`,
`season_crop FK?`, `region FK`, `channel` enum `app|ussd|sms|staff_web`,
`status` enum (31), `observed_on` date (reported), `device_created_at?`,
`received_at?`, `submitted_by_credential FK?`, `submitted_by_staff FK?`,
`submitted_by_member FK→Youth?` (who in the group), `gps_lat/lng?`,
`gps_accuracy_m?`, `reviewed_by?`, `reviewed_at?`, `query_message?`,
`supersedes FK→Submission?` (resubmission chain), `client_payload_hash`.
**`forms.SubmissionAnswer`**: `submission FK`, `question_key`,
`value_text?`, `value_number Decimal?`, `value_date?`, `value_json JSONB?`
(multi-choice/repeat), UQ(submission, question_key, repeat_index).
**`forms.SubmissionMedia`**: `submission FK`, `question_key`, `file`
(object-storage key), `content_type`, `size_bytes`, `sha256`,
`upload_status` enum `pending|uploading|complete|failed`,
`captured_at?`, `exif_stripped` bool.
**`sync.SyncBatch`**: `device FK`, `received_at`, `item_count`,
`accepted_count`, `rejected_count`, `payload_hash`.
**`sync.IdempotencyKey`**: `key` UQ, `actor_type/id`, `endpoint`,
`response_status`, `response_body JSONB`, `expires_at` (24h+).

### 30.6 Fieldwork, harvest, settlement, payments

**`fieldwork.FieldVisit`**: `code` UQ, `region FK`, `officer FK→StaffUser`,
`group FK?`, `youth FK?`, `plot_allocation FK?`, `planned_on`,
`visited_at?`, `visit_type` enum `routine|follow_up|verification|harvest`,
`status` enum `planned|done|missed|cancelled`, `findings?`,
`submission FK?` (if captured via form).
**`fieldwork.Issue`**: `region FK`, `group/youth/plot_allocation FK?`,
`category` enum `pest|disease|water|input|land|group|other`,
`severity` enum `low|medium|high|critical`, `description`,
`status` enum `open|in_progress|resolved|closed`, `owner FK`,
`due_date?`, `resolved_at?`, `resolution?`.
**`fieldwork.Intervention`**: `issue FK?`, `action_taken`, `done_by`,
`done_at`, `cost Decimal?`, `follow_up_on?`.

**`harvest.HarvestLot`**: `code` UQ, `region FK`, `season_crop FK`,
`plot_allocation FK`, `group FK?`, `youth FK?`, `collected_on`,
`collection_site FK?`, `gross_weight_kg Decimal`, `moisture_pct Decimal?`,
`status` enum (31), `received_by`, `receipt_photo FK?`.
**`harvest.GradingResult`**: `lot FK` 1-1, `grade` (config list),
`net_weight_kg Decimal`, `deduction_weight_kg Decimal`, `graded_by`,
`graded_at`, `notes?`.
**`harvest.Aggregation`**: `code` UQ, `season_crop FK`, `region FK`,
`total_net_weight_kg`, `status`; M2M lots via `AggregationLot`
(`aggregation FK`, `lot FK` UQ — a lot joins one aggregation).
**`harvest.Sale`**: `code` UQ, `aggregation FK?` / `lot FK?`, `buyer
FK→RegisterParty`, `sold_on`, `quantity_kg`, `price_per_kg Decimal`,
`gross_amount Decimal`, `status` enum `draft|confirmed|paid|cancelled`,
`invoice_ref?`, `rule_snapshot FK`.
**`harvest.Settlement`**: `code` UQ, `lot FK`, `sale FK?`, `status` enum
`draft|computed|approved|paid|reversed`, `gross_amount`, `total_deductions`,
`net_payable`, `rule_snapshot FK`, `computed_at`, `approved_by?`,
`reversal_of FK?`. Partial UQ: one non-reversed settlement per lot.
**`harvest.SettlementLine`**: `settlement FK`, `line_type` enum
`gross|input_deduction|lease_deduction|transport|other_deduction|
youth_share|group_share|project_share|rounding`, `description`,
`amount` signed Decimal, `youth FK?`, `group FK?`, `source_type/id?`.
Check: lines sum to `net_payable` allocation; shares sum to net.
**`accounting.PaymentInstruction`**: `code` UQ, `payee_type` enum
`youth|group|landowner|supplier|staff|other`, `youth/group/party FK?`,
`amount`, `method` enum `mpesa_b2c|bank|cash`, `destination_last4`,
`status` enum (31), `settlement_line FK?` partial UQ active,
`batch FK→PaymentBatch?`, `approved_by?`, `sent_at?`, `confirmed_at?`,
`failure_reason?`, `idempotency_key` UQ.
**`integrations.MpesaTransaction`** (append-only): `direction` enum
`b2c|c2b`, `conversation_id?`, `transaction_id` UQ?, `phone_last4`,
`amount`, `result_code?`, `raw_callback JSONB`, `received_at`,
`payment_instruction FK?`, `processed_at?`.

### 30.7 Accounting and budgets

**`accounting.Account`**: `code` UQ (e.g. `5100`), `name`, `account_type`
enum `asset|liability|equity|income|expense`, `parent FK?` (tree),
`is_postable` bool (leaves only), `is_active`.
**`accounting.Fund`**: donor/fund dimension — `name`, `donor FK→RegisterParty?`,
`code` UQ, `starts_on/ends_on?`.
**`accounting.AccountingPeriod`**: `year`, `month`, `status` enum
`open|closing|closed`, `closed_by?`, `closed_at?`, UQ(year, month).
**`accounting.JournalEntry`**: `code` UQ, `period FK`, `entry_date`,
`description`, `source_type`, `source_id`, `status` enum
`draft|posted|reversed`, `posted_by?`, `posted_at?`, `reversal_of FK?`,
`total_debit`, `total_credit` (denormalised, must be equal when posted).
**`accounting.JournalLine`**: `entry FK`, `account FK`, `debit Decimal`
default 0, `credit Decimal` default 0, `region FK?`, `season FK?`,
`activity FK→WorkplanItem?`, `fund FK?`, `party FK?`, `youth/group FK?`,
`memo?`. Checks: exactly one of debit/credit > 0; amounts ≥ 0.
**`accounting.Budget`**: `name`, `fund FK?`, `season FK?`, `status` enum
`draft|approved|revised|closed`, `approved_by?`.
**`accounting.BudgetLine`**: `budget FK`, `account FK?`, `activity FK?`,
`region FK?`, `period_start/end`, `amount`, UQ combination.
**`accounting.BankAccount`**: `name`, `kind` enum `bank|mpesa_till|mpesa_paybill|cash`,
`account_last4`, `gl_account FK→Account`.
**`accounting.StatementLine`**: `bank_account FK`, `txn_date`, `amount`
signed, `reference`, `narrative?`, `matched_journal_line FK?`,
`match_status` enum `unmatched|auto_matched|manual_matched|ignored`,
UQ(bank_account, reference, amount, txn_date) for import dedupe.

### 30.8 Project management, reporting, messaging, audit

**`projects.WorkplanItem`**: `parent FK?` (phase/activity tree), `title`,
`owner FK`, `region FK?`, `planned_start/end`, `actual_start/end?`,
`percent_complete` 0–100, `status` enum
`not_started|in_progress|blocked|done|cancelled`, `depends_on M2M?`,
`budget_line FK?`.
**`projects.Milestone`**: `title`, `due_date`, `workplan_item FK?`,
`evidence_required` bool, `status` enum `upcoming|achieved|missed`,
`achieved_at?`, `evidence_document FK?`.
**`projects.Task`**: `title`, `description?`, `assignee FK`, `created_by`,
`region FK?`, `workplan_item FK?`, `related_type/id?`, `priority` enum
`low|normal|high|urgent`, `due_date?` IDX, `status` enum (31),
`completed_at?`, `checklist JSONB`.
**`projects.CalendarEvent`**: `title`, `event_type` enum
`training|planting|distribution|visit|lease|harvest|payment|meeting|
report_due|deadline|other`, `starts_at`, `ends_at`, `all_day` bool,
`region FK?`, `owner FK?`, `source_type/id?` (auto-generated events),
`visibility` enum `project|region|owner`.
Auto events are regenerated from source rows; manual edits set
`is_overridden` so regeneration does not clobber them.
**`projects.Risk`**: `title`, `category`, `likelihood` 1–5, `impact` 1–5,
`score` computed, `mitigation`, `owner FK`, `review_date`, `status` enum
`open|monitoring|closed|occurred`; **`projects.Issue`** is fieldwork's
(30.6) — project-level blockers reuse `Risk` with `status=occurred` or a
`Task` flagged blocked. Do not create a second issue table.
**`projects.Meeting`**: `title`, `held_at`, `chair FK`, `attendees JSONB`,
`agenda?`, `minutes?`, `document FK?`; action items become `Task` rows
with `related_type=meeting`.
**`audit.Document`**: `title`, `category`, `file` (object key),
`version_no`, `supersedes FK?`, `region FK?`, `related_type/id?`,
`access_scope` enum `project|finance|restricted`, `uploaded_by`,
`retention_until?`.
**`reporting.Indicator`**: `code` UQ, `name`, `definition`, `unit`,
`source_query_key` (code-registered query, never raw SQL from users),
`target_value Decimal?`, `disaggregation JSONB`.
**`reporting.ReportDraft`**: `report_type` enum
`donor|management|region|season|financial`, `period_start/end`,
`region FK?`, `status` enum `draft|in_review|signed_off|sent`,
`figures JSONB` (system-computed), `narrative` text, `ai_model?`,
`prompt_log JSONB?`, `prepared_by`, `signed_off_by?`, `signed_off_at?`,
`sent_at?`, `obligation FK?`.
**`messaging.MessageTemplate`**: `key` UQ, `channel` enum `sms|ussd|email`,
`body_en`, `body_sw?`, `variables JSONB`.
**`messaging.Notification`**: `template FK?`, `recipient_type/id`,
`phone_last4`, `channel`, `body`, `status` enum
`queued|sent|delivered|failed`, `provider_ref?`, `sent_at?`,
`related_type/id?`.
**`audit.AuditLog`** (append-only): `actor_type` enum
`staff|youth_credential|system`, `actor_id`, `action`, `entity_type`,
`entity_id`, `before JSONB?`, `after JSONB?`, `reason?`, `ip?`,
`device FK?`, `created_at` IDX. No update/delete permission for any role,
including superuser, at DB grant level in production.

## 31. Enumerations and state transitions

Implement each as `TextChoices` in the owning app's `enums.py` and a
transition map in `services.py`: `{from_status: {to_status: guard_fn}}`.
Any transition not listed is rejected with error `invalid_transition`.

| Entity | Statuses | Key guards |
|---|---|---|
| Youth | registered, screened, eligible, ineligible, trained, grouped, allocated, active, harvested, settled, exited | eligible needs all checks pass/waived; grouped needs active membership; allocated needs active plot allocation; exited needs reason |
| Group | forming, active, suspended, closed | active needs size within config range or override; closed needs no active allocation/obligations |
| Lease | identified, negotiated, approved, signed, active, expired, terminated | approved needs maker-checker; signed needs document; active needs start date reached |
| Distribution | planned, approved, issued, acknowledged, reconciled, cancelled | issued needs stock + gates (training/plot) or override; acknowledged needs method+name |
| Submission | draft, queued, received, received_media_pending, accepted, queried, superseded | accepted/queried by scoped staff only; queried needs message |
| Obligation | upcoming, due, overdue, submitted, accepted, waived | computed from due/grace dates + submission status; waived needs reason+approver |
| HarvestLot | collected, graded, aggregated, sold, settled, rejected | graded needs GradingResult; settled needs approved settlement |
| Settlement | draft, computed, approved, paid, reversed | approved maker-checker; paid only when all lines' payments confirmed |
| Payment | draft, approved, sent, confirmed, failed, reversed, cancelled | approved maker-checker; confirmed only via callback/manual evidence |
| JournalEntry | draft, posted, reversed | posted needs balanced lines + open period |
| Task | todo, in_progress, blocked, done, cancelled | blocked needs reason; done stamps completed_at |
| PurchaseOrder | draft, approved, sent, partially_received, received, cancelled | approved per threshold config |
| ReportDraft | draft, in_review, signed_off, sent | signed_off by named staff ≠ preparer (**config**) |

Side effects per transition are listed in the service docstring and tested:
e.g. `Lease→active` creates payment schedule + calendar events;
`Submission→accepted` closes its obligation; `Payment→confirmed` posts/
clears the payment journal and may flip settlement to paid.

## 32. Constraints, indexes, migrations

Database-enforced (not only app-level):

- UQ: all `code` fields; `Youth.national_id_hash` where not null;
  `GroupMembership` partial UQ (one active chair etc.);
  `PlotAllocation` partial UQ (one active per plot+season);
  `Settlement` partial UQ (one non-reversed per lot);
  `PaymentInstruction.settlement_line` partial UQ (one active);
  `ReportingObligation` UQ(assignment, owner, due_date);
  `StockBalance` UQ(store, item, batch); `SubmissionAnswer`
  UQ(submission, question_key, repeat_index); `IdempotencyKey.key`;
  `MpesaTransaction.transaction_id` where not null.
- Check: exactly-one-owner constraints (credential, allocation,
  distribution target, attendance person); money/quantity ≥ 0 where
  stated; `ends_on >= starts_on`; journal line debit XOR credit;
  `percent_complete` 0–100; likelihood/impact 1–5.
- Exclusion: overlapping approved `ConfigVersion` ranges per setting+scope.
- FK `PROTECT` everywhere business; deleting a region/season/group with
  history must fail loudly.

Indexes (create with the model, not "later"): every `status`, `region`,
`season/season_crop`, `due_date`, `code`; composites
`(region, status)`, `(season_crop, status)`, `(group, status)`,
`(due_date, status)` on obligations/tasks, `(entity_type, entity_id,
created_at)` on audit, `(account, entry_date)` via journal join,
`(phone_e164)` on youth/party, trigram index on youth/party/group name
for search (`pg_trgm`).

Migrations: one logical change per migration, named
`0007_add_settlement_rule_snapshot`; never edit a merged migration;
expand-contract for renames (add new, backfill, switch, drop in later
release); data migrations idempotent and reversible where practical;
`makemigrations --check` in CI. Seed/reference data (roles, chart of
accounts template, config defaults, message templates) via management
command `seed_reference_data`, idempotent, not data migrations.

## 33. Permission and scope matrix

Roles are Django groups seeded by `seed_reference_data`; permissions are
capabilities, `StaffRegionScope` limits geography. `PM`=project manager,
`FO`=field officer, `AG`=agronomist, `TC`=training coordinator,
`PO`=procurement, `FIN`=finance/accountant, `ME`=M&E officer,
`DC`=data clerk, `AUD`=read-only auditor, `SYS`=system admin.
`●` full, `◐` own region/assigned only, `○` view, `—` none.
Adjust per client at scoping; the matrix is the seed, not hard code.

| Capability | PM | FO | AG | TC | PO | FIN | ME | DC | AUD | SYS |
|---|---|---|---|---|---|---|---|---|---|---|
| Youths/groups CRUD | ● | ◐ | ○ | ◐ | — | ○ | ○ | ◐ | ○ | ● |
| Eligibility waiver | ● | — | ◐ | — | — | — | — | — | ○ | — |
| Training/attendance | ● | ◐ | ◐ | ● | — | — | ○ | ◐ | ○ | ● |
| Land/leases | ● | ◐ | ◐ | — | — | ○ | ○ | ◐ | ○ | ● |
| Lease approval | ● | — | — | — | — | ◐ | — | — | ○ | — |
| Procurement/stock | ● | ○ | ○ | — | ● | ◐ | — | ◐ | ○ | ● |
| Input issue | ● | ◐ | ◐ | — | ◐ | ○ | — | — | ○ | ● |
| Form builder publish | ● | — | ◐ | — | — | — | ● | — | ○ | ● |
| Review submissions | ● | ◐ | ◐ | — | — | — | ● | ◐ | ○ | ● |
| Harvest/grading | ● | ◐ | ● | — | — | ○ | ○ | ◐ | ○ | ● |
| Settlement compute/approve | ◐ | — | — | — | — | ● | ○ | — | ○ | — |
| Payments approve/send | ◐ | — | — | — | — | ● | — | — | ○ | — |
| Journals/budgets/period close | ○ | — | — | — | — | ● | ○ | — | ○ | — |
| Workplan/tasks/risks | ● | ◐ | ◐ | ◐ | ◐ | ◐ | ◐ | ◐ | ○ | ● |
| Config change (material) | ●* | — | — | — | — | ◐* | — | — | ○ | ◐* |
| AI report sign-off | ● | — | — | — | — | ◐ | ● | — | ○ | — |
| User/credential admin | ● | ◐ | — | — | — | — | — | — | ○ | ● |
| Audit log view | ● | — | — | — | — | ◐ | ◐ | — | ● | ● |

`*` maker-checker: creator cannot approve own material change/payment.
Youth credential: only section 34 youth endpoints, own group/individual
rows. Registers (donor/landowner/supplier/buyer): no role exists.
Enforcement: permission class + selector scope filter on every endpoint;
object-level check on detail/update; export/report queries reuse selectors.

## 34. API catalogue

Base `/api/v1`. Staff auth: session (web) or JWT (staff mobile); youth
auth: device-bound token, youth namespace only. All list endpoints:
`?page=&page_size=(max 200)&search=&ordering=&status=&region=&season=`
plus resource filters; response `{count, next, previous, results}`.

### 34.1 Staff endpoints (pattern per resource)

For each resource `R` in: regions, sites, seasons, crops, youths, groups,
parties, training-events, parcels, leases, plots, plot-allocations,
input-items, stores, purchase-requests, purchase-orders, goods-receipts,
distributions, form-definitions, assignments, obligations, submissions,
field-visits, issues, harvest-lots, aggregations, sales, settlements,
payments, accounts, journals, budgets, workplan-items, milestones,
tasks, calendar-events, risks, meetings, documents, indicators,
report-drafts, config-settings:

```text
GET    /staff/R/                 list (scoped, filtered)
POST   /staff/R/                 create (service)
GET    /staff/R/{id}/            detail (scoped)
PATCH  /staff/R/{id}/            update (version required, 409 if stale)
POST   /staff/R/{id}/transition/ {to_status, reason?} guarded transition
DELETE /staff/R/{id}/            soft delete where allowed, else 405
```

### 34.2 Action and dashboard endpoints

```text
POST /staff/auth/login/  /logout/  /refresh/  /me/
GET  /staff/dashboard/pm/          next-due panel (14) in one payload
GET  /staff/dashboard/region/{id}/ completeness, stock, issues, budget
GET  /staff/calendar/?from=&to=&region=&type=   + /calendar/export.ics
GET  /staff/obligations/summary/?group_by=region|crop|period
POST /staff/submissions/{id}/accept/  /query/ {message}
POST /staff/distributions/{id}/issue/ /acknowledge/
POST /staff/harvest-lots/{id}/grade/  POST /staff/aggregations/{id}/sell/
POST /staff/settlements/compute/ {lot_ids[]}   POST /staff/settlements/{id}/approve/
POST /staff/payments/batch/  /{id}/approve/  /{id}/send/  /{id}/reverse/
POST /staff/journals/{id}/post/ /reverse/   POST /staff/periods/{id}/close/
POST /staff/config-versions/  /{id}/approve/  GET /staff/config/effective/?scope...
POST /staff/approvals/{id}/decide/ {decision, reason}
POST /staff/report-drafts/generate/ {type, period, region?}  /{id}/sign-off/ /send/
POST /staff/imports/{kind}/  (upload)  GET /staff/imports/{id}/errors/
POST /staff/exports/ {kind, filters} -> job -> signed URL
GET  /staff/audit/?entity_type=&entity_id=
GET  /staff/sync-health/
```

### 34.3 Youth and webhook endpoints

```text
POST /youth/auth/login/ {username, pin, device_uuid}
GET  /youth/me/                 own group/individual summary
GET  /youth/forms/              assigned published form versions + schema
GET  /youth/obligations/        own due dates and statuses
POST /youth/submissions/        create (client UUID, idempotent)
GET  /youth/submissions/        own statuses incl. query messages
POST /youth/media/init/         -> signed chunked-upload session
POST /youth/media/{id}/complete/ {sha256}
POST /webhooks/mpesa/b2c-result/  /mpesa/timeout/  /sms/delivery/ /ussd/
```

Youth responses never include other groups, finances beyond own
settlement statement summary (**config**), or staff data.

### 34.4 Errors, concurrency, idempotency

Error body, always: `{"error": {"code": "invalid_transition",
"message": "Human readable", "fields": {"due_date": ["..."]},
"request_id": "..."}}`. Codes: `validation_error` 400, `unauthenticated`
401, `forbidden_scope` 403, `not_found` 404 (also for out-of-scope ids —
do not leak existence), `version_conflict` 409 (body carries current
`version`), `invalid_transition` 409, `gate_not_met` 422 (body lists
unmet gates), `insufficient_stock` 422, `duplicate` 409,
`rate_limited` 429, `provider_error` 502.

PATCH and transitions require `version`; mismatch → `version_conflict`.
Creates that move money/stock and all youth submissions require
`Idempotency-Key` header; replay returns the original response.
OpenAPI is generated (drf-spectacular); CI fails if the committed
`openapi.yaml` differs — regenerate and review the diff like code.

## 35. Sync protocol (youth app and staff field mode)

1. **Bootstrap (online):** login → `GET /youth/forms/` +
   `/youth/obligations/` + reference data (own plot, group members for
   "submitted by", choice lists) with `reference_version` stamp. App
   stores in local DB (42) and shows "data as of" time.
2. **Capture (offline):** draft auto-saves locally; on submit, app assigns
   UUID, validates against schema locally, queues answers + media.
3. **Upload answers first:** `POST /youth/submissions/` with
   `Idempotency-Key: <uuid>`. Server validates form version known,
   credential owns the obligation/group, answers pass server validation.
   Duplicate UUID + same payload hash → 200 with existing status;
   same UUID + different hash → 409 `duplicate`.
4. **Upload media:** `media/init` per photo → chunked resumable upload to
   object storage (signed URLs) → `complete` with SHA-256. Server marks
   media complete; when all required media complete, submission moves
   `received_media_pending → received` and obligation → `submitted`.
5. **Status pull:** app polls `GET /youth/submissions/?since=<ts>` on
   sync; accepted/queried states and query message display in app;
   queried → youth edits → new submission with `supersedes` set.
6. **Reference refresh:** if `reference_version` changed, re-download
   forms/obligations; drafts on retired form versions still submit
   (server accepts known versions, maps by question key).

Payload example:

```json
{"id": "uuid", "form_version_id": "uuid", "obligation_id": "uuid",
 "observed_on": "2027-03-14", "device_created_at": "2027-03-14T09:31:00+03:00",
 "gps": {"lat": -0.0, "lng": 0.0, "accuracy_m": 8},
 "submitted_by_member_id": "uuid",
 "answers": [{"key": "crop_stage", "value": "vegetative"},
             {"key": "pest_seen", "value": true},
             {"key": "photo_main", "media_ref": "local-1"}],
 "media": [{"local_ref": "local-1", "question_key": "photo_main",
            "sha256": "...", "size_bytes": 412000}]}
```

Coordinates above are placeholders, not a real location. Retry: exponential
backoff, only on network/5xx; 4xx surfaces to user with plain-language
message. Server never trusts `device_created_at` for due-date logic;
lateness uses `observed_on` + `received_at` per **config**
`reporting.lateness_basis`.

## 36. Form schema format

`FormVersion.schema` JSONB, validated by a JSON Schema in code on save:

```json
{"title": {"en": "Crop status", "sw": "Hali ya zao"},
 "sections": [{"key": "main", "title": {"en": "Main", "sw": "Mkuu"},
   "questions": [
     {"key": "crop_stage", "type": "single_choice", "required": true,
      "label": {"en": "Growth stage", "sw": "Hatua ya ukuaji"},
      "choices": [{"value": "germination", "label": {"en": "Germination", "sw": "..."}},
                  {"value": "vegetative", "label": {"en": "Vegetative", "sw": "..."}}]},
     {"key": "pest_seen", "type": "boolean", "required": true,
      "label": {"en": "Pests seen?", "sw": "..."}},
     {"key": "pest_detail", "type": "text", "required": true,
      "relevant_when": {"question": "pest_seen", "equals": true},
      "label": {"en": "Describe", "sw": "..."}},
     {"key": "photo_main", "type": "photo", "required": true,
      "label": {"en": "Photo of crop", "sw": "..."}},
     {"key": "gps_point", "type": "gps", "required": false,
      "max_accuracy_m": 50, "label": {"en": "Location", "sw": "..."}}]}]}
```

Rules: question `key` stable across versions (renaming a key = new
question); types `text|number|decimal|boolean|single_choice|
multi_choice|date|photo|gps|signature|barcode|calculated`;
`calculated` carries a rules-engine expression (37), never code;
validation fields `min/max/pattern/min_length`; `relevant_when` supports
`equals|not_equals|in|greater_than` on one earlier question (keep it
simple; no arbitrary logic). Server re-validates every answer on submit —
client validation is UX only. Repeat groups: `{"type": "repeat",
"questions": [...]}` stored with `repeat_index`. Preview renders the same
schema in web and app — one renderer spec, two implementations, contract
tests with shared fixture schemas.

Schedule rule (`FormAssignment.schedule_rule`):
`{"frequency": "weekly|daily|fortnightly|monthly|growth_stage|custom",
"interval": 1, "anchor_date": "2027-03-01", "weekday": 1,
"grace_days": 3, "reminder_offsets_days": [2, 0],
"escalate_after_days": 5}` — all **config** per assignment. Obligation
generator (40) expands this into dated `ReportingObligation` rows.

## 37. Rules engine specification

### 37.1 Setting keys (seed catalogue)

| Key | Type | Starting default |
|---|---|---|
| `group.target_size` / `group.size_min` / `group.size_max` | int | 10 / 8 / 12 |
| `allocation.mode` | enum group/youth/both | group |
| `lease.signer_type` / `lease.payer_type` | enum | project / project |
| `lease.rent_basis` | enum | per_acre |
| `inputs.recovery_mode` | enum grant/loan/deduction | deduction |
| `inputs.issue_gates` | json list | [training_complete, plot_allocated] |
| `reporting.frequency` | enum | weekly (per assignment override) |
| `reporting.lateness_basis` | enum observed/received | observed |
| `harvest.price_per_kg` | decimal | set per season_crop, no default |
| `harvest.grading_deductions` | formula | moisture/grade table |
| `settlement.split` | json shares | youth/group 100% after deductions |
| `settlement.min_payout` | decimal | 0 |
| `payment.method` / `payment.timing_days` | enum/int | mpesa_b2c / 7 |
| `approvals.thresholds` | json | per action amounts |
| `eligibility.criteria` | json list | workshop-defined |
| `training.completion_rule` | enum attendance/assessment | attendance |

Defaults are starting templates for the workshop, not client decisions;
the UI labels unconfirmed defaults as such until approved.

### 37.2 Resolution and snapshots

`resolve(key, region=?, season_crop=?, group=?)` walks group →
season_crop → region → project, returns first approved version effective
on the transaction date, plus provenance. Cache per request; invalidate
on approval. On material transactions, `snapshot(context)` stores all
resolved keys used. Recomputing a historical settlement reads its
snapshot, never current config.

### 37.3 Formula expression tree

Stored JSON, evaluated by a whitelist evaluator (no `eval`):
nodes `{"op": "add|sub|mul|div|min|max|round|if|lookup", "args": [...]}`,
leaves `{"var": "net_weight_kg"}`, `{"const": "12.50"}` (Decimal string),
`{"lookup": {"table": "grade_deduction", "key_var": "grade"}}`.
Evaluator: typed Decimal arithmetic, division-by-zero → domain error,
unknown var → validation error at save time (dry-run with sample vars).
Every formula save runs stored test cases (`inputs → expected`) in the
admin UI before approval. Formula changes are material: maker-checker.

## 38. Settlement algorithm

```text
compute_settlement(lot, sale?):            # one DB transaction
  assert lot.status in (graded, sold) and no active settlement exists
  cfg = snapshot(lot)                      # price, deductions, split
  gross = round2(net_weight_kg * price_per_kg)
  lines = [gross line]
  for each deduction rule in cfg order:    # inputs, lease share,
      amount = evaluate(rule.formula, vars)  # transport, other
      cap at remaining gross unless cfg.allow_negative
      lines.append(deduction line, source refs)
  net = gross - sum(deductions)
  shares = split net by cfg.settlement.split
      (per youth equally / per member weight / group pot — config)
  rounding residual -> largest share (stated rule, line_type=rounding)
  assert sum(share lines) == net and net >= 0 or flagged for review
  create Settlement(draft->computed) + lines + rule_snapshot
  audit + outbox(settlement.computed)
```

Worked example (illustrative arithmetic only, not client figures):
net 800 kg × KES 50 = gross 40,000; input deduction 6,000; transport
1,000; net 33,000; group of 10 equal shares = 3,300 each; residual 0.
Tests must cover: zero harvest, deductions exceeding gross, odd cents
residual, reversed settlement recompute, price changed after compute
(snapshot wins), member joined/left mid-season (membership dates decide
share eligibility per **config** `settlement.member_eligibility`).

Approval → payment instructions per share line → batch → maker-checker →
Daraja B2C send with idempotency key `pay-<instruction_id>` → callback
confirms/fails (17). Statement rendering (PDF/SMS) reads lines only, so
what the youth sees always equals what was paid.

## 39. Accounting posting matrix

Starter chart (seed, client accountant confirms): 1000 Bank, 1010 M-Pesa
float, 1100 Receivables–buyers, 1200 Input stock, 1300 Advances–youth
inputs, 2000 Payables–suppliers, 2100 Payables–landowners, 2200
Payables–youth settlements, 3000 Grant fund balance, 4000 Grant income,
4100 Harvest sale income, 5000 Lease expense, 5100 Input expense, 5200
Training expense, 5300 Transport, 5400 Project staff costs, 5500 Admin.

| Event | Debit | Credit |
|---|---|---|
| Grant received | Bank | Grant income (fund dim) |
| Lease signed (commitment) | Lease expense* | Payables–landowners |
| Lease paid | Payables–landowners | Bank/M-Pesa |
| Inputs purchased (receipt) | Input stock | Payables–suppliers |
| Supplier paid | Payables–suppliers | Bank |
| Inputs issued, grant mode | Input expense | Input stock |
| Inputs issued, deduction/loan | Advances–youth inputs | Input stock |
| Harvest sold | Receivables–buyers | Harvest sale income |
| Buyer pays | Bank | Receivables–buyers |
| Settlement approved | Harvest clearing† | Payables–youth + Advances recovery |
| Youth paid | Payables–youth | M-Pesa float |
| Deduction recovered | (in settlement entry) | Advances–youth inputs |

`*` or prepaid asset amortised monthly — accountant's choice, **config**
`accounting.lease_recognition`. `†` clearing account 1150 so sale income
and youth share are not double-counted; exact treatment confirmed with
the client accountant at scoping and encoded once in
`accounting/posting.py` with a test per row of this table. Every posting
carries region/season/activity/fund dimensions from the source row.
Manual journals: draft → approve (≠ creator) → post; period close blocks
posting; corrections reverse, never edit.

## 40. Background jobs catalogue

All Celery tasks: idempotent, safe to re-run, log start/finish/counts,
alert on repeated failure. Beat schedules in code, times Africa/Nairobi.

| Task | Trigger | Does |
|---|---|---|
| `generate_obligations` | daily 01:00 | expand assignments 60 days ahead, idempotent UQ |
| `obligation_status_sweep` | hourly | upcoming→due→overdue, escalation flags |
| `send_due_reminders` | daily 08:00 | SMS per reminder offsets, dedupe per obligation+offset |
| `calendar_regenerate` | outbox + nightly | rebuild auto calendar events from sources |
| `lease_schedule_sweep` | daily | due/overdue lease payments, calendar + alerts |
| `stock_low_alert` | outbox on movement | notify PO/PM below threshold (**config**) |
| `payment_retry` | every 15 min | retry failed Daraja sends, max attempts, then manual queue |
| `mpesa_reconcile` | hourly + daily | match callbacks/statement lines, age unmatched |
| `outbox_relay` | every minute | publish pending outbox events |
| `export_job` / `import_job` | on request | spreadsheet/PDF generation, signed URL, expiry |
| `ai_report_draft` | on request | figures query → AI narrative → draft (18) |
| `indicator_snapshot` | nightly | compute indicator values per region/season |
| `backup_verify` | weekly | check last backup + restore-test reminder |
| `token_cleanup` | daily | expire idempotency keys, refresh families, exports |

## 41. Notifications

Templates seeded for: report due reminder, report overdue, submission
accepted, submission queried, training invitation, input distribution
day, harvest collection day, settlement ready, payment sent, lease
payment due (staff), approval waiting (staff), task overdue (staff).
Each: EN + SW body, variables validated at seed time, channel SMS first
(youths), email/in-app for staff. Sends go through `Notification` rows —
never direct provider calls from services — with dedupe key
`template+recipient+related+date` so retries never double-text.
Opt-out/consent (`Consent.messaging`) checked before youth sends.

## 42. Screens and mobile local storage

Web (React) routes: `/login`, `/dashboard` (PM next-due panel),
`/calendar`, `/tasks`, `/workplan`, `/youths`, `/groups`, `/training`,
`/land/parcels|leases|plots`, `/inputs/stock|procurement|distributions`,
`/forms`, `/submissions` (review queue), `/obligations`, `/fieldwork`,
`/harvest`, `/settlements`, `/payments`, `/accounting/*`, `/budgets`,
`/reports`, `/config`, `/approvals`, `/registers`, `/documents`,
`/admin/users|credentials|sync-health|audit`. Every list screen: search,
status/region/season filters, export button, empty state with next action.
Detail screens show lifecycle timeline (audit-derived) — one record story.

Youth app screens: login (group/individual), home (due forms, statuses),
form fill (sections, photo, GPS), drafts, outbox/sync status, messages,
settlement statement (if enabled), language toggle, help.
Staff field mode adds: visits, attendance, distribution acknowledgement,
harvest collection.

Flutter local DB (Drift/SQLite) tables: `cached_forms(id, version, schema,
downloaded_at)`, `obligations`, `drafts(id, form_version, answers_json,
updated_at)`, `outbox_submissions(id, payload_json, state, attempts,
last_error)`, `outbox_media(id, submission_id, local_path, sha256, state)`,
`reference_data(key, value_json, version)`. Media files in app-private
storage until server confirms, then deletable. App must survive process
death mid-upload and resume from outbox state.

## 43. Repository, configuration, seed data

```text
backend/  config/settings/{base,dev,staging,prod}.py  apps/ (6, 28.4)
          core/  manage.py  pyproject.toml  openapi.yaml
web/      src/{api(generated), pages, components, hooks}  package.json
mobile/   lib/{features, data, sync}  pubspec.yaml
infra/    docker-compose.yml  Dockerfile.*  deploy notes
docs/     this file, runbook, ADRs
```

Environment variables (secret manager in prod, `.env` locally, never
committed): `DATABASE_URL`, `REDIS_URL`, `DJANGO_SECRET_KEY`,
`ALLOWED_HOSTS`, `S3_*`, `MPESA_CONSUMER_KEY/SECRET`, `MPESA_SHORTCODE`,
`MPESA_CALLBACK_BASE_URL`, `SMS_PROVIDER_KEY`, `AI_PROVIDER_KEY`,
`FIELD_ENCRYPTION_KEY`, `SENTRY_DSN`. App fails fast on missing required
vars in prod settings.

Seed command creates: roles+permissions (33), config settings with
defaults (37.1, marked unconfirmed), chart of accounts (39), message
templates (41), one demo region/season only in dev. Factories
(`factory_boy`) per model for tests; a `make_demo_data` command builds a
full golden-path dataset for staging/training — clearly fake names.

## 44. Test cases (minimum bar)

Golden path E2E: seed → staff login → create region/season/crop → register
youths → eligibility → training+attendance → group of 10 → parcel+lease
(approve, sign) → plot+allocation → purchase inputs → receive stock →
distribute (gates pass) → publish form + assignment (weekly) →
obligations generated → youth app submits offline → sync → staff accepts
→ harvest lot → grade → aggregate → sale → settlement compute/approve →
payment batch/approve/send → Daraja callback → paid → journals balanced
→ donor report draft → sign-off. Assert state, audit rows, and money at
each step.

Negative/edge tests, each named and required in CI:

- Cross-region staff read/update/export denied; youth token on staff
  endpoint 403; register party has no login route.
- Duplicate submission UUID, partial media, stale form version, device
  clock skew, interrupted upload resume.
- Stock issue beyond balance blocked; override needs approver + reason.
- Plot allocation exceeding parcel area blocked; double allocation blocked.
- Settlement: deductions > gross, rounding residual, snapshot after price
  change, duplicate active settlement blocked, duplicate payment blocked.
- Journal unbalanced cannot post; closed period rejects posting;
  reversal restores balances; maker cannot approve own payment/config.
- Config overlap rejected; effective-dated change does not alter past
  settlement; formula evaluator rejects unknown var/div-zero/`eval` input.
- Obligation regeneration idempotent; reminder dedupe; escalation timing.
- M-Pesa duplicate/out-of-order/failed callbacks; manual confirmation
  needs evidence + approver.
- Import with bad rows: valid rows staged, errors reported, nothing
  half-committed.

Coverage target: services and posting/settlement/rules modules ≥ 90%
lines; overall ≥ 80%. Contract tests: OpenAPI diff, form-schema fixtures
shared web/mobile, sync payload fixtures.

## 45. Build order and definition of done

Build in section 25 phases; within each phase, order is models+migrations
→ services+tests → API+scope tests → web screens → mobile (phase 4) →
seed/demo data → docs update. A ticket is done when: migration reviewed,
service tests + scope tests pass, OpenAPI regenerated, audit/outbox wired,
seed updated if reference data changed, and the PM dashboard/calendar
reflect the new entity if it has dates or due states. No phase is "done"
on UI alone while money/stock/state logic is untested.

## 46. Safe defaults until the client confirms

Build proceeds on these; each is config (37) or seed data, changeable
without code. Workshop confirms or replaces them before first season.

| Decision | Starting default |
|---|---|
| Group size / allocation | 10 (8–12), plot per group |
| Lease signer/payer | project signs and pays |
| Input recovery | deduction from harvest proceeds |
| Reporting frequency | weekly per assignment, grace 3 days |
| Youth credential | group credential + member picker; individual allowed |
| Payment | M-Pesa B2C to youth/group phone, within 7 days of approval |
| Settlement split | equal shares among active members at harvest |
| Approvals | maker-checker on payments, settlements, material config |
| Language | English + Kiswahili in youth app and SMS |
| Area unit | hectares stored, acres displayed if client prefers |

## 47. Glossary

- **Obligation** — a dated duty to submit a form/report; drives reminders,
  completeness, and the PM next-due panel.
- **Rule snapshot** — frozen copy of config values used by a transaction.
- **Settlement** — computed statement turning graded harvest into net
  payable per youth/group after deductions.
- **Register** — donor/landowner/supplier/buyer record managed by staff;
  no login.
- **TOT** — training of trainers, before youth training.
- **Gate** — configurable precondition (e.g. training complete) blocking
  a transition unless an authorised override is recorded.
- **Maker-checker** — creator and approver of a material action differ.
