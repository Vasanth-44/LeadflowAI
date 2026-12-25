# LEADFLOW AI

Multi-tenant B2B lead intake, deterministic AI lead qualification, and CRM pipeline platform built with **FastAPI**, **PostgreSQL 16**, **SQLAlchemy 2**, **Alembic**, **Google Gemini**, **Next.js 16**, and **n8n**.

> **Core design principle:** LLMs extract structured context from unstructured inquiries; deterministic Python owns scoring rules, database transactions, and tenant isolation.

---

## Architecture Overview

```text
  Public Customer (/submit-inquiry, /embed/inquiry)
         │
         ▼
  Next.js Server Route (POST /api/inquiries)
  • Rate limit (10 req/min/IP) • Honeypot check • Validation
  • Attaches X-Intake-Secret server-side (never sent to browser)
         │
         ├──► Direct Mode (Vercel + Render): POST /api/v1/intake
         └──► Automation Mode (optional n8n): Webhook ─► FastAPI ─► Mailpit/SMTP ─► Qualify
         │
         ▼
  FastAPI Backend (backend/app)
  ├── Auth & RBAC       : scrypt hashing, revocable HTTP-only cookies, CSRF, OWNER/ADMIN/MEMBER
  ├── Multi-Tenancy     : All CRM tables strictly scoped by agency_id (cross-tenant -> 404)
  ├── AI Extraction     : Google Gemini structured JSON extraction (LeadAnalysis schema)
  ├── Scoring Engine    : Deterministic 0–100 score + HOT / WARM / COLD classification
  ├── Reliability       : Transactional Outbox (PENDING -> exponential backoff -> DEAD_LETTER)
  └── PostgreSQL 16     : 16 SQLAlchemy models managed via Alembic (pg8000 + Neon TLS)
         │
         ▼
  Next.js 16 CRM Dashboard (frontend/app)
  • Same-origin /api/v1/* proxy rewrite (preserves HTTP-only & CSRF cookies)
  • Overview, Leads (+ CSV export), Kanban Pipeline, Follow-ups, Analytics, Team, Integrations, Audit Logs
```

---

## Key Engineering Decisions

### 1. Structured AI Extraction + Deterministic Python Scoring
Gemini never assigns lead scores directly. Instead:
1. [gemini_client.py](backend/app/integrations/gemini_client.py) extracts typed attributes into `LeadAnalysis` (`industry`, `business_type`, `project_type`, `budget_min`, `budget_max`, `timeline`, `urgency`, `intent`, `buying_signals`, `missing_information`, `summary`).
2. [lead_scoring_service.py](backend/app/services/lead_scoring_service.py) applies explicit, auditable point weights (`0–100`):
   - **Budget Clarity:** up to `25` pts
   - **Buying Intent:** up to `25` pts (`ready_to_purchase` / `considering` / `researching`)
   - **Urgency:** up to `20` pts (`high` / `medium` / `low`)
   - **Requirement Clarity:** up to `15` pts
   - **Buying Signals:** up to `15` pts
3. Priority tiers map deterministically: **HOT** (`80–100`), **WARM** (`50–79`), **COLD** (`0–49`), stored alongside full JSONB breakdown in `lead_qualifications`. AI priority remains decoupled from the sales lifecycle stage (`Lead.status`).

### 2. Authentication, CSRF & Multi-Tenant Isolation
- **Password & Token Security** ([security.py](backend/app/core/security.py), [auth_service.py](backend/app/services/auth_service.py)):
  - Passwords hashed with memory-hard `hashlib.scrypt` + per-user random salt and verified with `hmac.compare_digest`.
  - Revocable sessions backed by `user_sessions` (SHA-256 hashed access and refresh tokens).
  - HTTP-only cookies (`leadflow_access`, `leadflow_refresh`) paired with double-submit `leadflow_csrf` cookie + `X-CSRF-Token` validation on state-changing requests.
- **Role-Based Access Control (RBAC)** ([deps.py](backend/app/api/deps.py)):
  - `OWNER`, `ADMIN`, and `MEMBER` roles enforced per route (e.g., destructive lead deletion and audit logs restricted to `OWNER`/`ADMIN`; workspace profile edits and member role changes restricted to `OWNER`).
- **Same-Origin Cookie Proxy** ([next.config.ts](frontend/next.config.ts)):
  - Next.js rewrites `/api/v1/:path*` to `BACKEND_INTERNAL_URL`, eliminating cross-origin cookie/CSRF issues between Vercel (`localhost:3000`) and Render (`127.0.0.1:8000`).

### 3. Transactional Outbox & Idempotency
- Every lead creation atomically commits three records in one transaction: `Lead`, `LEAD_CREATED` (`lead_activities`), and `LEAD_QUALIFICATION_REQUESTED` (`outbox_events`).
- Duplicate form submissions are blocked either safely via `idempotency_key` (`200` + `X-Idempotent-Replay: true`) or duplicate email + requirement matching (`409`).
- Failed qualifications update `Lead.ai_status = "FAILED"` and retry with exponential backoff before moving to `DEAD_LETTER`, where admins can requeue from the UI or `POST /api/v1/outbox/{id}/retry`.

### 4. PostgreSQL Connectivity (`pg8000` + Neon TLS)
- Uses pure-Python `pg8000` (`URL.create(...)`) in [database.py](backend/app/database.py) and [env.py](backend/alembic/env.py) (avoiding native C-extension blocks on locked-down Windows hosts).
- Automatically enables verified `ssl.create_default_context()` (`CERT_REQUIRED`, hostname check, SNI) for remote hosts such as **Neon PostgreSQL**, while keeping `{}` for local Docker/CI PostgreSQL instances (`127.0.0.1`, `localhost`, `postgres`).

### 5. Encrypted Workspace Credentials & Audit Trail
- Integration secrets (`smtp`, `telegram`, `website_webhook`, `wordpress`, `email_imap`) are encrypted at rest with **Fernet** (`CREDENTIAL_ENCRYPTION_KEY`) in `integrations` and never returned in API JSON responses.
- Security and workspace events (`WORKSPACE_CREATED`, `LOGIN_SUCCESS`, `LOGIN_FAILED`, `TEAM_INVITED`, `ROLE_CHANGED`, `CREDENTIAL_ROTATED`, `LEAD_CREATED`, `LEAD_DELETED`) are logged to `audit_logs` with sensitive keys redacted.

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Backend API** | Python 3.13, FastAPI, Pydantic v2, Uvicorn |
| **ORM & Migrations** | SQLAlchemy 2.0, Alembic (`head: 9c54b4359827`), `pg8000` |
| **Database** | PostgreSQL 16 (Docker locally; Neon PostgreSQL in production) |
| **AI Extraction** | Google Gemini SDK (`google-genai`) |
| **Frontend** | Next.js 16 (App Router + Turbopack), React 19, TypeScript, Tailwind CSS v4 |
| **Automation & Email** | n8n Community Edition, Mailpit (local SMTP capture) |
| **CI / Ops** | GitHub Actions, Caddy reverse proxy config, PowerShell `pg_dump` backup/restore |

---

## Repository Structure

```text
leadflow-ai/
├── .github/workflows/ci.yml           # Backend pytest + Frontend tsc/eslint/build CI
├── docker-compose.yml                 # Local Postgres 16, n8n, Mailpit (+ optional fullstack)
├── docs/PRODUCTION_DEPLOYMENT.md      # Production hosting & backup verification guide
├── backend/
│   ├── alembic/                       # Schema migrations (head: 9c54b4359827)
│   ├── app/
│   │   ├── api/routes/                # auth, leads, crm, qualifications, outbox, workspace, team, integrations, audit, intake, notifications
│   │   ├── core/                      # config.py, security.py (scrypt + Fernet), rate_limit.py
│   │   ├── integrations/              # gemini_client.py
│   │   ├── models/                    # 16 SQLAlchemy declarative models
│   │   ├── schemas/                   # Pydantic v2 request/response contracts
│   │   └── services/                  # Business logic & atomic DB transactions
│   └── tests/                         # 64 isolated PostgreSQL pytest tests
├── frontend/
│   ├── app/                           # App Router pages + /api/inquiries handler
│   ├── components/                    # AppShell (AuthContext), Kanban/Charts, Badges, PublicInquiryForm
│   ├── lib/                           # Typed API client with auto-CSRF + 401 refresh, inquiry-handler
│   ├── tests/                         # Node native test runner suite for /api/inquiries
│   └── proxy.ts                       # Edge route gate redirecting unauthenticated CRM visits to /login
├── infra/
│   ├── caddy/Caddyfile                # TLS reverse proxy & security headers
│   ├── postgres/init.sql              # Bootstraps n8n database
│   └── scripts/                       # backup-postgres.ps1 & restore-postgres.ps1
└── n8n/
    ├── README.md                      # Workflow architecture & Mailpit notes
    └── workflows/                     # Versioned workflow JSON exports
```

---

## Local Development Setup

### 1. Environment Files
Copy templates without committing `.env` files:
- Root: `.env.example` → `.env`
- Backend: `backend/.env.example` → `backend/.env`
- Frontend: `frontend/.env.example` → `frontend/.env.local`

Make sure `POSTGRES_PASSWORD` in root `.env` matches `DB_PASSWORD` in `backend/.env`, and `INTERNAL_SERVICE_SECRET` matches if running n8n locally.

### 2. Start Infrastructure (PostgreSQL, n8n, Mailpit)
```powershell
docker compose up -d
```

### 3. Run Database Migrations & Start Backend
```powershell
cd backend
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 4. Start Frontend
```powershell
cd frontend
npm install
npm run dev
```

### Local Service URLs
- **CRM Dashboard:** `http://localhost:3000`
- **Public Inquiry Form:** `http://localhost:3000/submit-inquiry`
- **FastAPI & Swagger Docs:** `http://127.0.0.1:8000/docs`
- **n8n Editor:** `http://localhost:5678`
- **Mailpit Web UI:** `http://localhost:8025`

---

## Deployment (Vercel + Render + Neon)

### Backend on Render (`backend/`)
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Required Env Vars:** `DB_HOST` (Neon host — enables TLS automatically via `ssl.create_default_context()`), `DB_PORT=5432`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `GEMINI_API_KEY`, `CREDENTIAL_ENCRYPTION_KEY`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax`, `APP_PUBLIC_URL`, `CORS_ORIGINS`, `INTAKE_WEBHOOK_SECRET`.

### Frontend on Vercel (`frontend/`)
- **Root Directory:** `frontend`
- **Required Env Vars:**
  - `BACKEND_INTERNAL_URL` = `https://<your-render-service>.onrender.com`
  - `NEXT_PUBLIC_API_URL` = `https://<your-render-service>.onrender.com`
  - `INTAKE_WEBHOOK_SECRET` = *(must match Render's `INTAKE_WEBHOOK_SECRET`)*
  - Optional: `NEXT_PUBLIC_APP_URL` and `NEXT_PUBLIC_HOSTED_FORM_URL`

> **Tenant Slug Note:** Public inquiry URLs with `?agency=<slug>` (for example `/submit-inquiry?agency=leadflow`) require an active workspace with that slug in PostgreSQL (or `?agency=default` / no `agency` param to route to the seeded default workspace).

For self-hosted VPS deployment with Caddy TLS and backup runbooks, see [docs/PRODUCTION_DEPLOYMENT.md](docs/PRODUCTION_DEPLOYMENT.md).

---

## Verification & Testing

### Backend (`backend/`, uses isolated `leadflow_test` DB with mocked Gemini/SMTP)
```powershell
.\venv\Scripts\python.exe -m compileall -q app tests alembic
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe -m alembic check
.\venv\Scripts\python.exe -m pytest -v   # 64 tests passing
```

### Frontend (`frontend/`)
```powershell
npm test             # 10 unit tests passing (node --test tests/inquiry-route.test.ts)
npx tsc --noEmit     # TypeScript strict check
npm run lint         # ESLint
npm run build        # Production Next.js build (23 routes)
```

### PostgreSQL Backup & Isolated Restore Check (Windows)
```powershell
powershell -ExecutionPolicy Bypass -File .\infra\scripts\backup-postgres.ps1 -DbUser <DB_USER>
powershell -ExecutionPolicy Bypass -File .\infra\scripts\restore-postgres.ps1 -BackupFile .\infra\backups\<file>.sql -TargetDatabase leadflow_backup_verify -DbUser <DB_USER>
```

---

## Current Scope & Explicit Boundaries
- **Implemented & Verified:** Multi-tenant session/CSRF/RBAC auth, Lead CRUD, Kanban pipeline, ownership assignment, internal notes, follow-ups with overdue tracking, manual outreach logs, CSV export (formula-safe), Gemini extraction + deterministic scoring, transactional outbox + dead-letter retry, encrypted integration configs, audit logs, public `/api/inquiries` → `/api/v1/intake` submission flow, and Neon TLS support.
- **Configured / Foundation Only:**
  - `AgencySubscription` stores workspace quota metadata (`FREE` tier, `enforcement_enabled=false`); live payment gateway billing is not enabled.
  - `meta_ads` and `google_ads` remain marked `PLANNED` adapters.
  - n8n workflow (`leadflow-ai-qualification.json`) runs in local Docker and is paused from production use until hosted on a dedicated node.
