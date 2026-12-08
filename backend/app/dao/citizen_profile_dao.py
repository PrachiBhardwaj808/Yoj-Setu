# app/dao/citizen_profile_dao.py
#
# Raw SQL operations for citizen_profiles table (PostgreSQL / Supabase).
# Enforces multi-user isolation by user_id and preserves missing values without
# fabricating defaults, while remaining backward-compatible with pre-003 NOT NULL constraints.

import json
from decimal import Decimal
from typing import Optional, Dict, Any
from app.db import get_connection
from app.services.profile_normalizer import parse_income_range

LEGACY_NOT_NULL_COLUMNS = (
    "rural_urban",
    "annual_income",
    "social_category",
    "family_size",
    "children_count",
    "disability_status",
    "bpl_status",
    "minority_status",
)


def _clean_nullable_str(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _serialize_profile_fields(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extracts known columns and packs any extra fields into raw_details JSON without fabricating defaults.
    Tracks explicitly null/empty legacy columns in raw_details['_null_fields'] so pre-003 DB defaults
    never masquerade as user-supplied answers on readback.
    """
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

    for str_col in (
        "full_name", "date_of_birth", "gender", "state", "district",
        "block", "village_city", "pincode", "rural_urban", "occupation",
        "education", "social_category", "marital_status", "disability_status",
        "bpl_status", "minority_status", "housing_status",
    ):
        if str_col in extracted:
            extracted[str_col] = _clean_nullable_str(extracted[str_col])

    if "age" in extracted:
        if extracted["age"] in (None, ""):
            extracted["age"] = None
        else:
            try:
                parsed_age = int(float(extracted["age"]))
                extracted["age"] = parsed_age if 0 <= parsed_age <= 150 else None
            except (ValueError, TypeError):
                extracted["age"] = None

    if "annual_income" in extracted:
        if extracted["annual_income"] in (None, ""):
            extracted["annual_income"] = None
        else:
            parsed_inc = parse_income_range(extracted["annual_income"])
            extracted["annual_income"] = parsed_inc if (parsed_inc is not None and parsed_inc >= 0) else None
    elif "annual_household_income" in extra and extra["annual_household_income"] not in (None, ""):
        parsed_inc = parse_income_range(extra["annual_household_income"])
        if parsed_inc is not None and parsed_inc >= 0:
            extracted["annual_income"] = parsed_inc

    if "family_size" in extracted:
        if extracted["family_size"] in (None, ""):
            extracted["family_size"] = None
        else:
            try:
                fs = int(float(extracted["family_size"]))
                extracted["family_size"] = fs if fs >= 1 else None
            except (ValueError, TypeError):
                extracted["family_size"] = None

    if "children_count" in extracted:
        if extracted["children_count"] in (None, ""):
            extracted["children_count"] = None
        else:
            try:
                cc = int(float(extracted["children_count"]))
                extracted["children_count"] = cc if cc >= 0 else None
            except (ValueError, TypeError):
                extracted["children_count"] = None

    if "disability_percentage" in extracted:
        if extracted["disability_percentage"] in (None, ""):
            extracted["disability_percentage"] = None
        else:
            try:
                dp = float(extracted["disability_percentage"])
                extracted["disability_percentage"] = dp if 0 <= dp <= 100 else None
            except (ValueError, TypeError):
                extracted["disability_percentage"] = None

    # Omit None values for legacy NOT NULL DEFAULT columns so pre-003 PostgreSQL
    # applies table defaults instead of raising NotNullViolation, while recording
    # their null state in raw_details['_null_fields'] for accurate readback.
    null_fields = []
    for col in LEGACY_NOT_NULL_COLUMNS:
        if col in extracted and extracted[col] is None:
            null_fields.append(col)
            del extracted[col]
        elif col not in extracted:
            null_fields.append(col)

    if null_fields:
        extra["_null_fields"] = null_fields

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
        extra = dict(raw)
    elif raw and isinstance(raw, str):
        try:
            extra = json.loads(raw)
        except Exception:
            extra = None

    if isinstance(extra, dict):
        null_fields = extra.pop("_null_fields", None)
        if isinstance(null_fields, list):
            for col in null_fields:
                if col in LEGACY_NOT_NULL_COLUMNS:
                    res[col] = None
        for k, v in extra.items():
            if k not in res or res[k] is None:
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
