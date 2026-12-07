#!/usr/bin/env python3
"""
Database migration CLI for Yoj-Setu (Supabase PostgreSQL).

Usage:
    python migrate.py           # Apply all pending migrations and seed initial schemes
    python migrate.py --status  # Show applied and pending migrations
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db import init_db_engine, close_pool
from app.migrations import run_migrations, get_migration_status
from app.services.scheme_ingestion_service import seed_schemes_if_empty


def main() -> int:
    parser = argparse.ArgumentParser(description="Yoj-Setu PostgreSQL Migration Runner")
    parser.add_argument("--status", action="store_true", help="Print migration status without applying changes")
    parser.add_argument("--no-seed", action="store_true", help="Skip seeding default schemes if table is empty")
    args = parser.parse_args()

    init_db_engine()
    try:
        if args.status:
            statuses = get_migration_status()
            if not statuses:
                print("No migration files found.")
                return 0
            for item in statuses:
                state = "APPLIED" if item["applied"] else "PENDING"
                extra = f" (applied_at={item['applied_at']})" if item["applied"] else ""
                print(f"[{state}] {item['filename']}{extra}")
            return 0

        applied = run_migrations()
        if applied:
            print(f"Successfully applied {len(applied)} migration(s): {', '.join(applied)}")
        else:
            print("Database schema is already up to date.")

        if not args.no_seed:
            seed_schemes_if_empty()
        return 0
    finally:
        close_pool()


if __name__ == "__main__":
    raise SystemExit(main())
