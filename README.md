# Yoj-Setu

> **Bridge to Citizens' Entitlements** — An intelligent welfare discovery, deterministic eligibility evaluation, and application assistance platform for Indian government schemes, backed by a centralized **Supabase PostgreSQL** database.

---

## Project Overview

**Yoj-Setu** connects citizens to relevant central and state government schemes (PM-KISAN, Ayushman Bharat PM-JAY, PM Awas Yojana, PM Surya Ghar, Post-Matric Scholarships, MGNREGA, and more). Citizen accounts, profiles, tracked applications, document readiness metadata, and scheme catalogs are stored in a centralized **Supabase PostgreSQL** database shared across all team members.

---

## System Architecture

```text
[ React + Vite Frontend (Port 5173) ]
               |
               | HTTP / JSON + Bearer JWT (Axios)
               v
[ FastAPI + Uvicorn Backend (Port 8000) ]
               |
               +--> Auth & OTP Services (JWT + bcrypt)
               +--> Deterministic Eligibility Engine & Recommendation Agent
               +--> PostgreSQL Connection Pool (psycopg3 + psycopg_pool)
                          |
                          v  (DATABASE_URL + sslmode=require)
            [ Centralized Supabase PostgreSQL ]
                          ^
                          |  (Direct SSL Connection)
            [ DBeaver Community Edition ]
```

---

## Technology Stack

### Backend & Database
- **Framework:** FastAPI (`uvicorn`) on Python 3.12+
- **Database:** PostgreSQL hosted on **Supabase**
- **Driver & Pooling:** `psycopg[binary]` + `psycopg-pool` connecting via `DATABASE_URL` (with `prepare_threshold=None` for Supavisor Pooler compatibility and `sslmode=require`)
- **Migrations:** Versioned raw SQL migrations (`backend/migrations/*.sql`) executed via `backend/migrate.py`
- **Authentication & Security:** JWT (`PyJWT`), Password Hashing (`bcrypt`), parameterized SQL queries, Supabase RLS (`002_rls_security.sql`), strict backend `user_id` isolation

### Frontend
- **Framework:** React 19 + Vite 8 + React Router v7 + Tailwind CSS v4
- **API Integration:** Axios (`frontend/src/services/*`) wired to `/api/*` endpoints (Auth, Schemes, Profile, Applications, Documents, Assistant)

---

## Prerequisites

- **Python:** 3.12+
- **Node.js:** v18+ (v20+ recommended) & **npm**
- **Git:** v2.30+
- **Supabase Project:** Shared team PostgreSQL `DATABASE_URL`
- **DBeaver Community Edition** *(optional, for visual DB management — see [`docs/DBEAVER_SETUP.md`](docs/DBEAVER_SETUP.md))*

---

## Centralized Team Setup Guide

Every teammate connects to the **same centralized Supabase PostgreSQL database**—nobody creates a separate local database.

### 1. Clone the Repository
```bash
git clone https://github.com/PrachiBhardwaj808/Yoj-Setu.git
cd Yoj-Setu
```

### 2. Backend Setup & Environment Variables
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1        # Windows PowerShell
# source venv/bin/activate          # macOS / Linux

pip install -r requirements.txt
copy .env.example .env              # macOS/Linux: cp .env.example .env
```

Edit `backend/.env` (never commit this file!) and fill in:
- **`DATABASE_URL`**: Your shared Supabase PostgreSQL connection string from **Supabase Dashboard → Connect → Session/Transaction Pooler** (`postgresql://postgres.<PROJECT_REF>:<PASSWORD>@aws-0-<REGION>.pooler.supabase.com:6543/postgres?sslmode=require`)
- **`JWT_SECRET_KEY`**: Shared/strong random hex string (`python -c "import secrets; print(secrets.token_hex(32))"`)
- **`OTP_HASH_SALT`**: Random secret string

### 3. Run Database Migrations
From `backend/`:
```powershell
python migrate.py --status
python migrate.py
```
This idempotently creates/verifies all PostgreSQL tables (`schema_migrations`, `users`, `otp_verifications`, `schemes`, `scheme_rules`, `scheme_documents`, `citizen_profiles`, `applications`, `user_documents`), triggers, RLS policies, and seeds default schemes if empty.

*(Optional one-time migration of legacy SQLite data: `python scripts/migrate_sqlite_to_postgres.py`)*

### 4. Start the Backend Server
```powershell
cd backend
.\venv\Scripts\uvicorn.exe main:app --reload --host 127.0.0.1 --port 8000
```
- API root: `http://127.0.0.1:8000`
- Swagger docs: `http://127.0.0.1:8000/docs`
- DB Health check: `GET http://127.0.0.1:8000/api/health/db`

### 5. Frontend Setup & Start
In a second terminal:
```bash
cd frontend
npm install
cp .env.example .env   # Windows: copy .env.example .env
npm run dev
```
Open `http://localhost:5173`.

### 6. Verify Centralized Database Connection
1. Check `GET http://127.0.0.1:8000/api/health/db` → should return `{"status": "healthy", "engine": "postgresql"}`.
2. Register a citizen or update profile/documents/tracked schemes in the app.
3. Verify the row appears immediately in **Supabase Dashboard → Table Editor** and **DBeaver** ([`docs/DBEAVER_SETUP.md`](docs/DBEAVER_SETUP.md)), and is visible from any teammate's laptop connected to the same `DATABASE_URL`.

---

## Documentation Index

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — Full-stack system architecture, backend modules, and communication flow
- [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md) — Complete PostgreSQL schema, columns, constraints, indexes, and ER diagram
- [`docs/DATABASE_MIGRATIONS.md`](docs/DATABASE_MIGRATIONS.md) — Versioned migration runner, history, and workflow for schema updates
- [`docs/DBEAVER_SETUP.md`](docs/DBEAVER_SETUP.md) — Connecting DBeaver Community Edition to Supabase PostgreSQL
- [`backend/.env.example`](backend/.env.example) / [`.env.example`](.env.example) — Environment variable templates

---

## Testing Commands

### Backend (`backend/`)
```powershell
.\venv\Scripts\python.exe -m pytest -v
```
*(Offline SQL/migration/engine unit tests always run; live PostgreSQL integration tests execute automatically when `DATABASE_URL` is configured in `backend/.env`.)*

### Frontend (`frontend/`)
```bash
npm test       # Unit tests
npm run lint   # Oxlint
npm run build  # Production Vite bundle check
```

---

## Team
**Team Hackops — Chitkara University**
