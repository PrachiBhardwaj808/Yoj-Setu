# Database Migrations Guide (PostgreSQL / Supabase)

Yoj-Setu uses a lightweight, version-controlled raw SQL migration runner ([`backend/app/migrations.py`](../backend/app/migrations.py) + [`backend/migrate.py`](../backend/migrate.py)) stored directly in GitHub under `backend/migrations/`.

---

## How It Works

1. Every schema change lives in a numbered `.sql` file inside `backend/migrations/` (e.g. `001_initial_schema.sql`, `002_rls_security.sql`).
2. Applied migrations are recorded in the `public.schema_migrations` table along with their **SHA-256 checksum** and timestamp.
3. Before executing migrations, the runner acquires a PostgreSQL advisory lock (`pg_advisory_lock(84729103)`) so two teammates starting the backend simultaneously never race or duplicate schema changes.
4. Each pending migration runs inside an atomic PostgreSQL transaction (`BEGIN` … `COMMIT`).
5. Migrations also run automatically during FastAPI startup (`lifespan` → `init_database()`).

---

## Migration History

| Version | File | Description |
|---|---|---|
| `001` | `backend/migrations/001_initial_schema.sql` | Creates `users`, `otp_verifications`, `schemes`, `scheme_rules`, `scheme_documents`, `citizen_profiles`, `applications`, `user_documents`, constraints, indexes, and `updated_at` triggers. |
| `002` | `backend/migrations/002_rls_security.sql` | Enables Row Level Security (RLS) on all tables and restricts Supabase `anon`/`authenticated` PostgREST access to public active scheme catalog tables only. |
| `003` | `backend/migrations/003_tier1_scheme_trust_and_profile_nullability.sql` | Adds scheme trust metadata (`verification_status`, `is_demo_data`, `last_checked_date`, `rule_version`, `trust_note`) and drops fabricated `NOT NULL`/`DEFAULT` values on `citizen_profiles`. |

---

## Running Migrations (Teammate Workflow)

Make sure `backend/.env` has your `DATABASE_URL` configured, then from `backend/`:

```powershell
# 1. Check applied vs pending migrations
.\venv\Scripts\python.exe migrate.py --status

# 2. Apply pending migrations and seed initial schemes (if empty)
.\venv\Scripts\python.exe migrate.py
```

### Migrating Legacy Data from `backend/yojsetu.db` (One-Time Only)
If your team has existing records in the old local SQLite snapshot (`backend/yojsetu.db`) that should be preserved in Supabase PostgreSQL, run the idempotent data migration script **once** from a single teammate's machine:

```powershell
cd backend
.\venv\Scripts\python.exe scripts\migrate_sqlite_to_postgres.py
```

This script copies users, OTP verification logs, schemes, rules, documents, citizen profiles, applications, and user documents inside one transaction (`ON CONFLICT DO NOTHING`) and resets PostgreSQL `IDENTITY` sequences cleanly.

---

## Adding Future Schema Changes

1. **Never edit an already-applied migration file** (`001_*`, `002_*`, etc.) — doing so will raise a checksum mismatch error to protect shared database integrity.
2. Create a new sequential file, e.g. `backend/migrations/003_add_scheme_bookmarks.sql`.
3. Write idempotent PostgreSQL DDL (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`).
4. Test it locally against Supabase:
   ```powershell
   python migrate.py --status
   python migrate.py
   ```
5. Commit the new `.sql` migration file to GitHub so all teammates automatically receive and apply it on their next `git pull`.
