#!/usr/bin/env python3
"""
One-time idempotent data migration script: SQLite (backend/yojsetu.db) -> Supabase PostgreSQL.

Preserves existing users, OTP verification logs, schemes, rules, documents,
citizen profiles, applications, and user documents without duplicating rows.

Usage:
    python scripts/migrate_sqlite_to_postgres.py
"""

import json
import os
import sqlite3
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.db import init_db_engine, db_transaction, close_pool
from app.migrations import run_migrations

SQLITE_PATH = os.path.join(BACKEND_DIR, "yojsetu.db")


def _to_bool(val, default=False):
    if val is None or val == "":
        return default
    return bool(int(val)) if isinstance(val, (int, str)) and str(val).strip().lstrip("-").isdigit() else bool(val)


def _to_int(val, default=None):
    if val is None or (isinstance(val, str) and not val.strip()):
        return default
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return default


def _to_float(val, default=None):
    if val is None or (isinstance(val, str) and not val.strip()):
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _to_nullable_str(val):
    if val is None:
        return None
    s = str(val).strip()
    return s if s != "" else None


def _to_json_str(val):
    if val is None or val == "":
        return None
    if isinstance(val, (dict, list)):
        return json.dumps(val)
    try:
        parsed = json.loads(val)
        return json.dumps(parsed)
    except Exception:
        return json.dumps({"raw": str(val)})


def migrate_data() -> None:
    if not os.path.exists(SQLITE_PATH):
        print(f"[migrate-data] No legacy SQLite database found at {SQLITE_PATH}. Nothing to migrate.")
        return

    init_db_engine()
    run_migrations()

    sqlite_conn = sqlite3.connect(SQLITE_PATH)
    sqlite_conn.row_factory = sqlite3.Row

    try:
        scur = sqlite_conn.cursor()
        with db_transaction() as pg_conn:
            pcur = pg_conn.cursor(dictionary=True)

            # 1. Users
            users = scur.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
            for u in users:
                pcur.execute(
                    """
                    INSERT INTO users (
                        id, full_name, email, phone, password_hash,
                        is_phone_verified, is_email_verified, role,
                        is_active, onboarding_complete, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, NOW()), COALESCE(%s, NOW()))
                    ON CONFLICT DO NOTHING
                    """,
                    (
                        u["id"], u["full_name"], _to_nullable_str(u["email"]), u["phone"], u["password_hash"],
                        _to_bool(u["is_phone_verified"], True),
                        _to_bool(u["is_email_verified"], False),
                        _to_nullable_str(u["role"]) or "citizen",
                        _to_bool(u["is_active"], True),
                        _to_bool(u["onboarding_complete"], False),
                        _to_nullable_str(u["created_at"]), _to_nullable_str(u["updated_at"]),
                    ),
                )

            # Build phone -> pg user_id map in case conflicts skipped existing IDs
            pcur.execute("SELECT id, phone FROM users")
            pg_user_by_phone = {r["phone"]: r["id"] for r in pcur.fetchall()}
            sqlite_user_id_to_pg = {
                u["id"]: pg_user_by_phone.get(u["phone"], u["id"])
                for u in users
            }

            # 2. OTP verifications
            otps = scur.execute("SELECT * FROM otp_verifications ORDER BY id ASC").fetchall()
            for o in otps:
                mapped_uid = sqlite_user_id_to_pg.get(o["user_id"]) if o["user_id"] else None
                pcur.execute(
                    """
                    INSERT INTO otp_verifications (
                        id, user_id, phone, otp_hash, purpose, expires_at, attempts, verified, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, NOW()))
                    ON CONFLICT DO NOTHING
                    """,
                    (
                        o["id"], mapped_uid, o["phone"], o["otp_hash"], o["purpose"],
                        o["expires_at"], _to_int(o["attempts"], 0), _to_bool(o["verified"], False),
                        _to_nullable_str(o["created_at"]),
                    ),
                )

            # 3. Schemes
            schemes = scur.execute("SELECT * FROM schemes ORDER BY id ASC").fetchall()
            for s in schemes:
                pcur.execute(
                    """
                    INSERT INTO schemes (
                        id, external_scheme_id, name, description, benefits, category,
                        government_level, state, department, source_url, source_name,
                        application_url, application_method, status, last_updated, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, NOW()), COALESCE(%s, NOW()))
                    ON CONFLICT DO NOTHING
                    """,
                    (
                        s["id"], s["external_scheme_id"], s["name"], s["description"], s["benefits"],
                        s["category"], _to_nullable_str(s["government_level"]) or "Central",
                        _to_nullable_str(s["state"]) or "All India",
                        s["department"], s["source_url"], _to_nullable_str(s["source_name"]) or "MyScheme Portal",
                        s["application_url"], _to_nullable_str(s["application_method"]) or "Online",
                        _to_nullable_str(s["status"]) or "Active",
                        _to_nullable_str(s["last_updated"]), _to_nullable_str(s["created_at"]),
                    ),
                )

            pcur.execute("SELECT id, external_scheme_id FROM schemes")
            pg_scheme_by_ext = {r["external_scheme_id"]: r["id"] for r in pcur.fetchall()}
            sqlite_scheme_id_to_pg = {
                s["id"]: pg_scheme_by_ext.get(s["external_scheme_id"], s["id"])
                for s in schemes
            }

            # 4. Scheme Rules & Documents (insert only for schemes without existing rules/docs)
            for s in schemes:
                pg_sid = sqlite_scheme_id_to_pg[s["id"]]
                pcur.execute("SELECT COUNT(*) AS cnt FROM scheme_rules WHERE scheme_id = %s", (pg_sid,))
                if pcur.fetchone()["cnt"] == 0:
                    rules = scur.execute("SELECT * FROM scheme_rules WHERE scheme_id = ?", (s["id"],)).fetchall()
                    for r in rules:
                        pcur.execute(
                            """
                            INSERT INTO scheme_rules (scheme_id, field_name, operator, field_value, is_mandatory, raw_condition_text)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            """,
                            (pg_sid, r["field_name"], r["operator"], r["field_value"], _to_bool(r["is_mandatory"], True), r["raw_condition_text"]),
                        )

                pcur.execute("SELECT COUNT(*) AS cnt FROM scheme_documents WHERE scheme_id = %s", (pg_sid,))
                if pcur.fetchone()["cnt"] == 0:
                    docs = scur.execute("SELECT * FROM scheme_documents WHERE scheme_id = ?", (s["id"],)).fetchall()
                    for d in docs:
                        pcur.execute(
                            """
                            INSERT INTO scheme_documents (scheme_id, document_name, is_mandatory, description)
                            VALUES (%s, %s, %s, %s)
                            """,
                            (pg_sid, d["document_name"], _to_bool(d["is_mandatory"], True), d["description"]),
                        )

            # 5. Citizen Profiles
            profiles = scur.execute("SELECT * FROM citizen_profiles ORDER BY id ASC").fetchall()
            for p in profiles:
                mapped_uid = sqlite_user_id_to_pg.get(p["user_id"])
                if not mapped_uid:
                    continue
                age_val = _to_int(p["age"])
                if age_val is not None and (age_val < 0 or age_val > 150):
                    age_val = None
                dis_pct = _to_float(p["disability_percentage"])
                if dis_pct is not None and (dis_pct < 0 or dis_pct > 100):
                    dis_pct = None
                income_val = max(0.0, _to_float(p["annual_income"], 0.0))
                fam_size = max(1, _to_int(p["family_size"], 1))
                child_cnt = max(0, _to_int(p["children_count"], 0))

                pcur.execute(
                    """
                    INSERT INTO citizen_profiles (
                        user_id, full_name, date_of_birth, age, gender, state, district,
                        block, village_city, pincode, rural_urban, annual_income, occupation,
                        education, social_category, marital_status, family_size, children_count,
                        disability_status, disability_percentage, bpl_status, minority_status,
                        housing_status, raw_details, created_at, updated_at
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb,
                        COALESCE(%s, NOW()), COALESCE(%s, NOW())
                    )
                    ON CONFLICT (user_id) DO NOTHING
                    """,
                    (
                        mapped_uid, p["full_name"], _to_nullable_str(p["date_of_birth"]), age_val,
                        _to_nullable_str(p["gender"]), p["state"], p["district"], p["block"], p["village_city"],
                        _to_nullable_str(p["pincode"]), _to_nullable_str(p["rural_urban"]) or "Rural",
                        income_val, p["occupation"], p["education"],
                        _to_nullable_str(p["social_category"]) or "General",
                        _to_nullable_str(p["marital_status"]), fam_size, child_cnt,
                        _to_nullable_str(p["disability_status"]) or "No", dis_pct,
                        _to_nullable_str(p["bpl_status"]) or "No",
                        _to_nullable_str(p["minority_status"]) or "No",
                        _to_nullable_str(p["housing_status"]), _to_json_str(p["raw_details"]),
                        _to_nullable_str(p["created_at"]), _to_nullable_str(p["updated_at"]),
                    ),
                )

            # 6. Applications
            apps = scur.execute("SELECT * FROM applications ORDER BY id ASC").fetchall()
            for a in apps:
                mapped_uid = sqlite_user_id_to_pg.get(a["user_id"])
                if not mapped_uid:
                    continue
                mapped_sid = sqlite_scheme_id_to_pg.get(a["scheme_id"]) if a["scheme_id"] else None
                pcur.execute(
                    """
                    INSERT INTO applications (
                        application_id, user_id, scheme_id, external_scheme_id, status,
                        submission_date, applied_date, metadata, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, COALESCE(%s, NOW()), COALESCE(%s, NOW()))
                    ON CONFLICT DO NOTHING
                    """,
                    (
                        a["application_id"], mapped_uid, mapped_sid, a["external_scheme_id"],
                        _to_nullable_str(a["status"]) or "planning",
                        _to_nullable_str(a["submission_date"]), _to_nullable_str(a["applied_date"]),
                        _to_json_str(a["metadata"]), _to_nullable_str(a["created_at"]), _to_nullable_str(a["updated_at"]),
                    ),
                )

            # 7. User Documents
            udocs = scur.execute("SELECT * FROM user_documents ORDER BY id ASC").fetchall()
            for d in udocs:
                mapped_uid = sqlite_user_id_to_pg.get(d["user_id"])
                if not mapped_uid:
                    continue
                pcur.execute(
                    """
                    INSERT INTO user_documents (
                        document_id, user_id, document_type, document_name, file_path,
                        file_size, mime_type, verification_status, metadata,
                        uploaded_at, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, COALESCE(%s, NOW()), COALESCE(%s, NOW()), COALESCE(%s, NOW()))
                    ON CONFLICT DO NOTHING
                    """,
                    (
                        d["document_id"], mapped_uid, d["document_type"], d["document_name"],
                        _to_nullable_str(d["file_path"]), _to_int(d["file_size"]), _to_nullable_str(d["mime_type"]),
                        _to_nullable_str(d["verification_status"]) or "pending", _to_json_str(d["metadata"]),
                        _to_nullable_str(d["uploaded_at"]), _to_nullable_str(d["created_at"]), _to_nullable_str(d["updated_at"]),
                    ),
                )

            # 8. Reset PostgreSQL identity sequences to MAX(id)
            for table in (
                "users", "otp_verifications", "schemes", "scheme_rules",
                "scheme_documents", "citizen_profiles", "applications", "user_documents"
            ):
                pcur.execute(
                    f"""
                    SELECT setval(
                        pg_get_serial_sequence('{table}', 'id'),
                        COALESCE((SELECT MAX(id) FROM {table}), 1),
                        (SELECT EXISTS (SELECT 1 FROM {table}))
                    )
                    """
                )

        print(
            f"[migrate-data] Completed SQLite -> PostgreSQL migration: "
            f"{len(users)} users, {len(otps)} OTPs, {len(schemes)} schemes, "
            f"{len(profiles)} profiles, {len(apps)} applications, {len(udocs)} user_documents."
        )
    finally:
        sqlite_conn.close()
        close_pool()


if __name__ == "__main__":
    migrate_data()
