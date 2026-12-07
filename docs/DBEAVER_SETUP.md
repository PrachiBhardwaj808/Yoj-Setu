# DBeaver Setup Guide for Yoj-Setu (Supabase PostgreSQL)

Use **DBeaver Community Edition** to visually inspect schemas, tables, relationships, and live records in the shared **Supabase PostgreSQL** database.

> **Security Rules:**
> - **Never** install or run a separate local PostgreSQL server for DBeaver. Connect directly to the shared Supabase project.
> - **Never** commit database passwords, `.env` files, or DBeaver connection export files (`data-sources.json`, `.dbeaver/`) to GitHub.

---

## 1. Install DBeaver Community Edition

Download and install **DBeaver Community Edition** for your OS (Windows / macOS / Linux) from the official website:
- https://dbeaver.io/download/

*(Do not install DBeaver inside the Git repository.)*

---

## 2. Obtain Connection Details from Supabase

1. Open your project in the **Supabase Dashboard** (`https://supabase.com/dashboard`).
2. Click **Connect** (top toolbar) or navigate to **Project Settings → Database**.
3. Under **Connection String** / **Connection Parameters**, choose **Session pooler** (recommended for IPv4 compatibility across home/college Wi-Fi networks) or **Direct connection** (if your network supports IPv6).
4. Note the 5 connection fields:

| Parameter | Where to Find It | Example Format |
|---|---|---|
| **Host** | Session pooler host | `aws-0-<region>.pooler.supabase.com` |
| **Port** | Pooler port | `5432` (**Session pooler — recommended for DBeaver**) |
| **Database** | Default DB name | `postgres` |
| **Username** | Pooler user includes project ref | `postgres.<YOUR_PROJECT_REF>` |
| **Password** | Your Supabase Database Password | *(stored privately in your local `backend/.env`)* |

> **Tip:** If using **Direct connection**, Host is `db.<YOUR_PROJECT_REF>.supabase.co`, Port is `5432`, and Username is `postgres`. If direct connection times out on your laptop due to IPv4-only Wi-Fi, switch to **Session pooler** (`5432`).

---

## 3. Create the PostgreSQL Connection in DBeaver

1. Open **DBeaver** → click **New Database Connection** (plug `+` icon) → select **PostgreSQL** → **Next**.
2. In the **Main** tab, enter:
   - **Connect by:** `Host`
   - **Host:** `aws-0-<region>.pooler.supabase.com`
   - **Port:** `5432`
   - **Database:** `postgres`
   - **Username:** `postgres.<YOUR_PROJECT_REF>`
   - **Password:** `<your-supabase-db-password>`
   - Check **Save password locally** (never export/commit it).
3. Configure **SSL** (Required by Supabase):
   - Click the **SSL** tab in the same dialog.
   - Check **Use SSL**.
   - Set **SSL mode** to **`require`**.
   - *(Optional)* Under **Driver properties**, confirm `sslmode` = `require`.
4. Click **Test Connection…**.
   - If DBeaver prompts to download the PostgreSQL JDBC driver, click **Download**.
   - You should see **Connected** with PostgreSQL version info.
5. Click **Finish**.

---

## 4. Viewing Schemas, Tables, and Relationships

1. In DBeaver's **Database Navigator** (left panel), expand:
   `postgres` → **Databases** → `postgres` → **Schemas** → `public` → **Tables**.
2. You will see all Yoj-Setu tables:
   - `schema_migrations`
   - `users`
   - `otp_verifications`
   - `schemes`
   - `scheme_rules`
   - `scheme_documents`
   - `citizen_profiles`
   - `applications`
   - `user_documents`
3. **Inspect Table Relationships (ER Diagram):**
   - Double-click the **`public`** schema (or right-click `Tables` → **View Diagram**) to open DBeaver's live **ER Diagram** showing all Primary Keys and Foreign Keys (`ON DELETE CASCADE`, `ON DELETE SET NULL`).
   - Double-click any table and open the **Properties**, **Constraints**, **Foreign Keys**, or **Data** tab to inspect columns, types, and live rows.

---

## 5. Executing SQL Queries in DBeaver

Open a SQL editor via **SQL Editor → New SQL Script** (or press `Ctrl + ]`), and run read/diagnostic queries against the shared Supabase database:

```sql
-- Check applied migrations
SELECT version, filename, applied_at
FROM public.schema_migrations
ORDER BY version;

-- Inspect seeded schemes and rule counts
SELECT s.id, s.external_scheme_id, s.name, s.category, COUNT(r.id) AS rule_count
FROM public.schemes s
LEFT JOIN public.scheme_rules r ON r.scheme_id = s.id
GROUP BY s.id, s.external_scheme_id, s.name, s.category
ORDER BY s.id;

-- Inspect registered users and whether they have citizen profiles
SELECT u.id, u.full_name, u.phone, u.onboarding_complete, cp.state, cp.occupation
FROM public.users u
LEFT JOIN public.citizen_profiles cp ON cp.user_id = u.id
ORDER BY u.id DESC;
```

---

## 6. Verifying Two-Way Synchronization (App ↔ DBeaver)

1. **App → DBeaver:**
   - Start the Yoj-Setu backend and frontend, register a user or track a scheme under `/schemes`, and update a document status under `/documents`.
   - In DBeaver, open the `users`, `citizen_profiles`, `applications`, or `user_documents` table → click **Refresh** (`F5`). Your new/updated row appears immediately.
2. **DBeaver → App:**
   - Insert or update a valid active scheme in DBeaver (or update a user's `citizen_profiles.state` / `applications.status` following application constraints):
     ```sql
     UPDATE public.schemes
     SET benefits = '₹6,000 / year direct transfer (DBT)'
     WHERE external_scheme_id = 'SCH-PM-KISAN-001';
     COMMIT;
     ```
   - Refresh the `/schemes` page in Yoj-Setu; the updated benefit text from PostgreSQL renders immediately.

*(Remember: if auto-commit is off in DBeaver's SQL editor, click **Commit** / press `Ctrl+Shift+Enter` or run `COMMIT;` so other connections see your change.)*

---

## 7. Team Member Connection Instructions

Every teammate can connect their own DBeaver installation to the **exact same** Supabase database:
1. Get the shared Supabase Host, Port, Database (`postgres`), Username (`postgres.<PROJECT_REF>`), and DB Password privately from the project lead (e.g., via password manager or private team channel — never via GitHub).
2. Follow Sections 1–3 above on your laptop.
3. Because everyone connects to the same Supabase PostgreSQL instance, records created by any teammate in the Yoj-Setu app or in DBeaver are immediately visible to everyone else.
