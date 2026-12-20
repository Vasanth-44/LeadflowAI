# LEADFLOW AI

AI-powered Lead Qualification and CRM Automation Platform built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.x**, **Alembic**, **Google Gemini**, **n8n**, and **Next.js**.

## Architecture

```text
Webhook / CRM UI
       │
       ▼
     n8n (Auth + Payload Validation)
       │
       ▼
   FastAPI (/api/v1/leads, /qualify, /analytics)
       ├──► Gemini AI (Structured Lead Extraction via Pydantic)
       ├──► Python Scoring Engine (Deterministic 0-100 + HOT/WARM/COLD)
       └──► PostgreSQL (leads, lead_qualifications, lead_activities)
       │
       ▼
  Next.js CRM Dashboard (Analytics, Pipeline Filters, Timeline)
```

## Project Structure

- `backend/` — FastAPI application, SQLAlchemy 2.x models, Alembic migrations, Gemini integration, deterministic scoring service, and pytest suite
- `frontend/` — Next.js App Router CRM dashboard with Tailwind CSS
- `n8n/` — Exported n8n workflow definitions (`leadflow-ai-qualification.json`, `leadflow-error-handler.json`) and setup guide
- `infra/postgres/init.sql` — PostgreSQL initialization script (creates the `n8n` database)
- `docker-compose.yml` — Orchestrates `postgres`, `n8n`, and optional `--profile fullstack` (`backend`, `frontend`) containers

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` (plus `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env.local` for local dev) and fill in your credentials.
2. Start PostgreSQL and n8n:
   ```powershell
   docker compose up -d
   ```
3. Or build and run the full stack (`postgres`, `n8n`, `backend`, `frontend`):
   ```powershell
   docker compose --profile fullstack up -d --build
   ```

## Local Development

### Backend
```powershell
cd backend
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Run backend tests (uses isolated `leadflow_test` database configured in `backend/tests/conftest.py`):
```powershell
.\venv\Scripts\python.exe -m pytest -v
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

## Key API Endpoints

- `GET /` & `GET /api/v1/health` — Service health
- `POST /api/v1/leads` — Create lead (`LEAD_CREATED` activity logged atomically)
- `GET /api/v1/leads` — List leads with pagination, status/source filters, and search
- `GET /api/v1/leads/analytics` — Dashboard totals, average score, status/priority/source breakdowns
- `GET /api/v1/leads/{lead_id}` / `PUT` / `DELETE` — Lead details, updates (`STATUS_CHANGED` / `LEAD_UPDATED`), deletion
- `POST /api/v1/leads/{lead_id}/qualify` — Gemini structured extraction + deterministic Python scoring + `LEAD_QUALIFIED` activity
- `GET /api/v1/leads/{lead_id}/qualifications` — Qualification history
- `GET /api/v1/leads/{lead_id}/activities` — Chronological activity timeline
