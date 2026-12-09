# Youth Agri Project

Youth agriculture grant project system for Kenya — 3-year project benefiting a few thousand youths, groups of ~10 per region, offline crop reporting, harvest, ready-market sale, M-Pesa settlement, integrated accounting and AI-assisted donor reporting.

## Structure

- `backend/` — Django 5.2 LTS + Django REST Framework, PostgreSQL, Celery/Redis, Docker. Staff-only back office API. See `backend/README.md`.
- `frontend/` — Next.js 16 + TypeScript staff web app. See `frontend/README.md`.
- `mobile/` — Flutter youth reporting app, offline-first, Android-first. See `mobile/README.md`.
- `docs/` — Technical design (47 sections, v2.0 business design).

## Status

Backend is under active completion work — auth, youth token auth, M-Pesa/SMS/AI adapters and missing endpoints are being finished. See `backend/README.md` for the current gaps list. Do not use for real money or real youth reports until that work lands.

## Quick start

Backend (Docker, PostgreSQL 16 + Redis): see `backend/README.md`.
Frontend: `cd frontend && npm install && npm run dev`
Mobile: `cd mobile && flutter pub get && flutter run`
