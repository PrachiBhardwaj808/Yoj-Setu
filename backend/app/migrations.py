# app/migrations.py
#
# Reproducible, version-controlled raw SQL migration runner for PostgreSQL / Supabase.
# Tracks applied migrations in `schema_migrations` with SHA-256 checksums and uses
# PostgreSQL advisory locks to prevent concurrent execution races across teammates.

import hashlib
import os
from typing import List, Dict, Any

from app.db import get_connection

MIGRATIONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "migrations",
)
MIGRATION_ADVISORY_LOCK_ID = 84729103

SCHEMA_MIGRATIONS_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(100) PRIMARY KEY,
    filename VARCHAR(255) NOT NULL,
    checksum VARCHAR(64) NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


def _compute_checksum(sql_text: str) -> str:
    return hashlib.sha256(sql_text.encode("utf-8")).hexdigest()


def discover_migrations() -> List[Dict[str, str]]:
    """Returns ordered migration files from backend/migrations/*.sql."""
    if not os.path.isdir(MIGRATIONS_DIR):
        return []
    files = sorted(f for f in os.listdir(MIGRATIONS_DIR) if f.lower().endswith(".sql"))
    migrations = []
    for filename in files:
        version = filename.split("_", 1)[0]
        full_path = os.path.join(MIGRATIONS_DIR, filename)
        with open(full_path, "r", encoding="utf-8") as fh:
            sql_text = fh.read()
        migrations.append({
            "version": version,
            "filename": filename,
            "path": full_path,
            "sql": sql_text,
            "checksum": _compute_checksum(sql_text),
        })
    return migrations


def get_migration_status() -> List[Dict[str, Any]]:
    """Lists all discovered migrations along with applied status in PostgreSQL."""
    migrations = discover_migrations()
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(SCHEMA_MIGRATIONS_DDL)
        conn.commit()
        cur.execute("SELECT version, filename, checksum, applied_at FROM schema_migrations ORDER BY version ASC")
        applied_rows = {row["version"]: row for row in cur.fetchall()}
    finally:
        conn.close()

    status_list = []
    for m in migrations:
        applied = applied_rows.get(m["version"])
        status_list.append({
            "version": m["version"],
            "filename": m["filename"],
            "applied": bool(applied),
            "checksum_matches": (applied["checksum"] == m["checksum"]) if applied else None,
            "applied_at": str(applied["applied_at"]) if applied else None,
        })
    return status_list


def run_migrations() -> List[str]:
    """
    Applies all pending SQL migrations in ascending order inside transactions.
    Idempotent and safe to run on startup or via CLI (`python migrate.py`).
    Returns a list of newly applied migration filenames.
    """
    migrations = discover_migrations()
    if not migrations:
        return []

    applied_now: List[str] = []
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_ADVISORY_LOCK_ID,))
        try:
            cur.execute(SCHEMA_MIGRATIONS_DDL)
            conn.commit()

            cur.execute("SELECT version, filename, checksum FROM schema_migrations")
            existing = {row["version"]: row for row in cur.fetchall()}

            for m in migrations:
                version = m["version"]
                if version in existing:
                    if existing[version]["checksum"] != m["checksum"]:
                        raise RuntimeError(
                            f"Checksum mismatch for already-applied migration '{m['filename']}'. "
                            "Do not modify applied migration files; create a new numbered migration instead."
                        )
                    continue

                # Execute migration SQL and record version atomically
                cur.execute(m["sql"])
                cur.execute(
                    """
                    INSERT INTO schema_migrations (version, filename, checksum)
                    VALUES (%s, %s, %s)
                    """,
                    (version, m["filename"], m["checksum"]),
                )
                conn.commit()
                applied_now.append(m["filename"])
                print(f"[migrations] Applied {m['filename']}")
        except Exception:
            conn.rollback()
            raise
        finally:
            try:
                cur.execute("SELECT pg_advisory_unlock(%s)", (MIGRATION_ADVISORY_LOCK_ID,))
                conn.commit()
            except Exception:
                pass
    finally:
        conn.close()

    return applied_now
