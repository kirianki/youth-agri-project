# Youth Agri — Youth Reporting App (Flutter)

Offline-first Android app for youths in the Youth Agriculture project
(Kenya). Kobo-style form capture, built for this project: youths sign in
with a **group or individual credential**, fill reporting forms with text
and **photo evidence**, and submit offline. The project sets the reporting
frequency (daily / weekly / fortnightly / monthly / per growth stage) —
it is never hard-coded weekly.

Youths see **only their own** forms, due dates, and submission statuses.
Staff use the Next.js back office; donors, landowners, suppliers, and
buyers have **no login** and are managed by staff.

Source of truth: `workspace/youth-agri-django-project/` (Django backend)
and `workspace/your_files/youth-agri-technical-design/youth-agri-technical-design.md`
(47 sections, v2.0) — form schema §36, sync §13, youth credentials §7.2,
schedule §12.

## What is in this repo

```
lib/
  main.dart / app.dart            entry point, theme, locale
  core/                           config, Result type, EN/SW strings, app state
  data/
    models/                       credential, form schema, obligation,
                                  submission, config bundle
    local/                        Hive CE encrypted store (+ in-memory store)
    api/                          ApiClient, YouthApi
    demo/                         bundled demo data (DEMO_MODE only)
    sync/                         store-and-forward sync service
  domain/                         pure-Dart form engine, schedule rules,
                                  photo compression contract
  features/
    auth/                         sign-in (group/individual) + PIN
    home/                         next report due, due list, sync status
    forms/                        form list, form fill, question widgets
    submissions/                  my reports + detail (incl. fix & resend)
    notifications/                reminders, staff questions
    settings/                     language, data freshness, sign out
  widgets/                        status chips, offline banner
test/                             flutter_test unit tests
android/                          Android runner (see note below)
```

## Run it

Prerequisites: Flutter SDK 3.24+ (Dart 3.5+), Android SDK for device builds.

```bash
flutter pub get
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000   # Android emulator
# or against a real backend:
flutter run --dart-define=API_BASE_URL=https://api.example.org
# Demo mode — no backend needed, clearly labelled mock data:
flutter run --dart-define=DEMO_MODE=true
# Tests + static analysis:
flutter test
flutter analyze
# Debug APK:
flutter build apk --debug
```

Demo accounts (demo mode only): group `kikundi-nakuru-014` / PIN `1234`;
individual `wanjiru-087` / PIN `4321`.

> **Android runner note:** the `android/` folder contains the standard
> Flutter runner files. `gradle-wrapper.jar` is intentionally not
> committed (it is a binary shipped with the Flutter SDK template). On a
> machine with the Flutter SDK, run `flutter create --platforms=android .`
> once to regenerate the platform folders if anything is missing, then
> rebuild. The Dart code in `lib/` and `test/` is complete as shipped.

## How sync works (design §13)

1. **Answers first** — a finished report is queued in the encrypted
   on-device outbox and sent as JSON. The submission id is a
   client-generated UUID, and every request carries an `Idempotency-Key`,
   so re-sending never duplicates a report.
2. **Media second** — photos are compressed on device (1600px / JPEG 75),
   EXIF stripped, uploaded one at a time. A submission is only
   `received` once its required media are confirmed, otherwise
   `received_media_pending`.
3. **Reference data down** — forms, obligations, and the signed config
   bundle sync down with a version stamp. The app shows how stale its
   data is.
4. **Failures stay queued** — no network, server error, or a killed app
   mid-sync loses work; the outbox retries. Device time is stored for
   evidence only; the server receipt time is authoritative.

## Shared phones

Several youths may share one phone. Each signs in with their own
username + PIN. **Signing out wipes that youth's data from the phone**
(`LocalStore.clearAll`) so the next person cannot see it.

## Storage

Hive CE encrypted boxes (AES-256). The encryption key lives in secure
storage (Android Keystore) via `flutter_secure_storage`, never in the
boxes or in code. If the organisation later requires SQLCipher, only
`lib/data/local/local_store.dart` changes.

## Language

English / Kiswahili toggle in Settings. All user-facing strings live in
`lib/core/localization.dart`. Kiswahili translations were written for
this project — have a native speaker review them before the first
training cohort.

## Backend gaps — closed 2026-12-09 (update: the Django backend now implements them)

These endpoints were missing when this app was built. The backend
completion work of 2026-12-09 implemented all of them — the app's
"not yet available" fallbacks for them are now out of date and should
be re-tested live on the next Flutter pass (this README is updated;
the Dart code was not rebuilt):

| Endpoint | Status in backend |
|---|---|
| `POST /api/v1/youth/auth/token/` (username + PIN → token) | **Live.** Header is `Authorization: Youth <token>` (raw token `<uuid>.<secret>`, sha256-hashed server-side, 30-day expiry, lockout after 5 bad PINs). Response: `{"token": "…", "expires_at": "…", "credential": {username, owner_type, youth_id, group_id}, "device_uuid": "…"}`. Wrong PIN / revoked → 401; locked → 423. |
| `GET /api/v1/youth/forms/` (assigned form versions) | **Live.** Assigned published versions with schema + `schedule_rule`, scoped to the credential. |
| `GET /api/v1/youth/obligations/` (my due/overdue) | **Live.** Own obligations only, `?status=` / `?due_before=` / `?due_after=`. |
| `GET /api/v1/youth/config/` (signed config bundle) | **Live.** Own plot allocations, group members (no phones), choice lists, `reference_version`, resolved reporting config, own settlement summary. |
| `POST /api/v1/youth/submissions/{id}/media/` (photo upload) | **Live.** Multipart jpeg/png/webp, 10 MB max, sha256, idempotent per (submission, question_key, sha256). EXIF is **not** stripped on the server (Pillow is not installed) — `exif_stripped` is honestly `False`. |
| `GET / POST /api/v1/youth/submissions/` | **Live**, youth-token authenticated, `Idempotency-Key` required on create. |
| `POST /api/v1/youth/sync/` | **Live.** Offline batch intake, per-item accepted/rejected. |

Also live since then: `POST /api/v1/auth/login/` (staff, session + JWT),
so the Next.js frontend's sign-in gap is closed too. **Still to verify:**
this app has not yet been run against the live backend (no Flutter SDK
was available here) — run `flutter test` + a live sign-in + submit flow
before the first training cohort.

## Testing

`flutter test` — form engine (skip logic, validation, answer encoding),
schedule rules (weekly/fortnightly/custom/growth-stage, home sorting),
models (credential exactly-one-owner, §36 schema, submission
idempotency/supersedes), outbox ordering and overwrite, API client
(offline/401/500 mapping, Idempotency-Key header).
