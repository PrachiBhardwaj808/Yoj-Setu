# app/dao/citizen_profile_dao.py
#
# Raw SQL operations for citizen_profiles table (PostgreSQL / Supabase).
# Enforces multi-user isolation by user_id.

import json
from decimal import Decimal
from typing import Optional, Dict, Any
from app.db import get_connection


def _serialize_profile_fields(data: Dict[str, Any]) -> Dict[str, Any]:
    """Extracts known columns and packs any extra fields into raw_details JSON."""
    known_keys = {
        "full_name", "date_of_birth", "age", "gender", "state", "district",
        "block", "village_city", "pincode", "rural_urban", "annual_income",
        "occupation", "education", "social_category", "marital_status",
        "family_size", "children_count", "disability_status",
        "disability_percentage", "bpl_status", "minority_status", "housing_status",
    }
    extracted: Dict[str, Any] = {}
    extra: Dict[str, Any] = {}
    for k, v in data.items():
        if k in known_keys:
            extracted[k] = v
        elif k not in ("id", "user_id", "created_at", "updated_at", "raw_details"):
            extra[k] = v

    if "age" in extracted:
        if extracted["age"] in (None, ""):
            extracted["age"] = None
        else:
            try:
                extracted["age"] = int(extracted["age"])
            except (ValueError, TypeError):
                extracted["age"] = None

    if "annual_income" in extracted:
        if extracted["annual_income"] in (None, ""):
            extracted["annual_income"] = 0.0
        else:
            try:
                extracted["annual_income"] = float(extracted["annual_income"])
            except (ValueError, TypeError):
                extracted["annual_income"] = 0.0

    if "family_size" in extracted:
        if extracted["family_size"] in (None, ""):
            extracted["family_size"] = 1
        else:
            try:
                extracted["family_size"] = max(1, int(extracted["family_size"]))
            except (ValueError, TypeError):
                extracted["family_size"] = 1

    if "children_count" in extracted:
        if extracted["children_count"] in (None, ""):
            extracted["children_count"] = 0
        else:
            try:
                extracted["children_count"] = max(0, int(extracted["children_count"]))
            except (ValueError, TypeError):
                extracted["children_count"] = 0

    if "disability_percentage" in extracted:
        if extracted["disability_percentage"] in (None, ""):
            extracted["disability_percentage"] = None
        else:
            try:
                extracted["disability_percentage"] = float(extracted["disability_percentage"])
            except (ValueError, TypeError):
                extracted["disability_percentage"] = None

    extracted["raw_details"] = json.dumps(extra) if extra else None
    return extracted


def _format_row(row: Optional[dict]) -> Optional[dict]:
    if not row:
        return None
    res = dict(row)
    if isinstance(res.get("annual_income"), Decimal):
        res["annual_income"] = float(res["annual_income"])

    raw = res.get("raw_details")
    extra = None
    if isinstance(raw, dict):
        extra = raw
    elif raw and isinstance(raw, str):
        try:
            extra = json.loads(raw)
        except Exception:
            extra = None

    if isinstance(extra, dict):
        for k, v in extra.items():
            if k not in res:
                res[k] = v
    return res


def get_profile_by_user_id(user_id: int) -> Optional[dict]:
    """Fetches citizen profile for the specified user_id (strict isolation)."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = "SELECT * FROM citizen_profiles WHERE user_id = %s LIMIT 1"
        cursor.execute(sql, (user_id,))
        row = cursor.fetchone()
        return _format_row(row)


def upsert_profile(user_id: int, profile_data: Dict[str, Any]) -> dict:
    """
    Atomically inserts or updates the citizen profile for user_id using PostgreSQL ON CONFLICT.
    """
    fields = _serialize_profile_fields(profile_data)
    columns = list(fields.keys())

    insert_cols = ["user_id"] + columns
    placeholders = ["%s"] + [
        "%s::jsonb" if col == "raw_details" else "%s"
        for col in columns
    ]
    params = [user_id] + [fields[col] for col in columns]

    update_assignments = [
        f"{col} = EXCLUDED.{col}"
        for col in columns
    ]
    if not update_assignments:
        update_assignments = ["updated_at = NOW()"]

    sql = f"""
        INSERT INTO citizen_profiles ({', '.join(insert_cols)})
        VALUES ({', '.join(placeholders)})
        ON CONFLICT (user_id) DO UPDATE SET
            {', '.join(update_assignments)}
        RETURNING *
    """

    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, tuple(params))
        row = cursor.fetchone()
        conn.commit()
        return _format_row(row)


def delete_profile(user_id: int) -> bool:
    """Deletes citizen profile by user_id."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = "DELETE FROM citizen_profiles WHERE user_id = %s"
        cursor.execute(sql, (user_id,))
        conn.commit()
        return cursor.rowcount > 0
