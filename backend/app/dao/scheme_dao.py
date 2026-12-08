# app/dao/scheme_dao.py
#
# Raw SQL operations for schemes, scheme_rules, and scheme_documents (PostgreSQL / Supabase).
# Supports both pre-003 and post-003 schemas without breaking existing queries.

from typing import Optional, List, Dict, Any
from app.db import get_connection, db_transaction

ALLOWED_SORT_COLUMNS = {
    "id": "id",
    "name": "name",
    "category": "category",
    "state": "state",
    "last_updated": "last_updated",
    "created_at": "created_at",
}

DEMO_TRUST_NOTES = {
    "SCH-PM-KISAN-001": "Demo ruleset: simplified occupation/income check; verify official landholding & exclusion rules on pmkisan.gov.in.",
    "SCH-AYUSHMAN-002": "Demo ruleset: approximate income cap; official PM-JAY eligibility uses SECC 2011 and state criteria.",
    "SCH-SURYA-GHAR-003": "Demo ruleset: simplified housing check; verify roof ownership and domestic connection rules on pmsuryaghar.gov.in.",
    "SCH-POST-MATRIC-004": "Demo ruleset: simplified age/income cap; verify category & institution enrollment rules on scholarships.gov.in.",
    "SCH-MGNREGA-005": "Demo ruleset: simplified rural adult residency check; job card registration is handled via Gram Panchayat.",
    "SCH-PMAY-006": "Demo ruleset: simplified combined threshold; official PMAY-U/G schemes have separate EWS/LIG and SECC rules.",
}


def _is_missing_trust_column_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        col in msg
        for col in ("verification_status", "is_demo_data", "last_checked_date", "rule_version", "trust_note")
    ) and ("does not exist" in msg or "undefined column" in msg)


def insert_scheme(
    external_scheme_id: str,
    name: str,
    description: str,
    benefits: str,
    category: str,
    government_level: str = "Central",
    state: str = "All India",
    department: str = "Ministry of Agriculture & Farmers Welfare",
    source_url: str = "https://myscheme.gov.in",
    source_name: str = "MyScheme Portal",
    application_url: str = "https://pmkisan.gov.in",
    application_method: str = "Online",
    status: str = "Active",
    verification_status: str = "unverified",
    is_demo_data: bool = True,
    last_checked_date: Optional[str] = None,
    rule_version: str = "1.0-demo",
    trust_note: Optional[str] = None,
) -> int:
    """Inserts a new scheme record and returns its PostgreSQL primary key ID."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            sql = """
                INSERT INTO schemes (
                    external_scheme_id, name, description, benefits, category,
                    government_level, state, department, source_url, source_name,
                    application_url, application_method, status,
                    verification_status, is_demo_data, last_checked_date, rule_version, trust_note
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """
            cursor.execute(
                sql,
                (
                    external_scheme_id, name, description, benefits, category,
                    government_level, state, department, source_url, source_name,
                    application_url, application_method, status,
                    verification_status, is_demo_data, last_checked_date, rule_version, trust_note,
                ),
            )
        except Exception as exc:
            if not _is_missing_trust_column_error(exc):
                raise
            conn.rollback()
            sql_legacy = """
                INSERT INTO schemes (
                    external_scheme_id, name, description, benefits, category,
                    government_level, state, department, source_url, source_name,
                    application_url, application_method, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """
            cursor.execute(
                sql_legacy,
                (
                    external_scheme_id, name, description, benefits, category,
                    government_level, state, department, source_url, source_name,
                    application_url, application_method, status,
                ),
            )
        row = cursor.fetchone()
        conn.commit()
        return row["id"]


def _normalize_row(row: dict | None) -> dict | None:
    if row is None:
        return None
    row = dict(row)
    if "title" not in row or not row["title"]:
        row["title"] = row.get("name", "")
    if "benefitAmount" not in row or not row["benefitAmount"]:
        row["benefitAmount"] = row.get("benefits", "")
    ext_id = row.get("external_scheme_id", "")
    if "verification_status" not in row or not row["verification_status"]:
        row["verification_status"] = "needs_review" if ext_id in DEMO_TRUST_NOTES else "unverified"
    if "is_demo_data" not in row or row["is_demo_data"] is None:
        row["is_demo_data"] = True
    if "rule_version" not in row or not row["rule_version"]:
        row["rule_version"] = "1.0-demo"
    if ("trust_note" not in row or not row["trust_note"]) and ext_id in DEMO_TRUST_NOTES:
        row["trust_note"] = DEMO_TRUST_NOTES[ext_id]
    if row.get("last_checked_date") is not None:
        row["last_checked_date"] = str(row["last_checked_date"])
    return row


def get_all_schemes(
    category: Optional[str] = None,
    state: Optional[str] = None,
    status: Optional[str] = "Active",
    search: Optional[str] = None,
    sort_by: str = "id",
    sort_order: str = "ASC",
    limit: Optional[int] = None,
    offset: int = 0,
) -> List[dict]:
    """
    Fetches schemes from PostgreSQL with optional filtering, searching, sorting, and pagination.
    """
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        conditions = []
        params: list[Any] = []

        if status and isinstance(status, str):
            conditions.append("status = %s")
            params.append(status)

        if category and isinstance(category, str) and category.lower() != "all":
            conditions.append("LOWER(category) = LOWER(%s)")
            params.append(category.strip())

        if state and isinstance(state, str) and state.lower() not in ("all", "all india"):
            conditions.append("(LOWER(state) = LOWER(%s) OR LOWER(state) = 'all india')")
            params.append(state.strip())

        if search and isinstance(search, str) and search.strip():
            like_pattern = f"%{search.strip()}%"
            conditions.append(
                "(name ILIKE %s OR COALESCE(description, '') ILIKE %s OR COALESCE(category, '') ILIKE %s OR COALESCE(benefits, '') ILIKE %s)"
            )
            params.extend([like_pattern, like_pattern, like_pattern, like_pattern])

        where_clause = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        sort_col = ALLOWED_SORT_COLUMNS.get((sort_by or "id").lower(), "id")
        order_dir = "DESC" if (sort_order or "").upper() == "DESC" else "ASC"

        sql = f"SELECT * FROM schemes{where_clause} ORDER BY {sort_col} {order_dir}, id ASC"
        if limit is not None and limit > 0:
            sql += " LIMIT %s OFFSET %s"
            params.extend([int(limit), max(0, int(offset))])

        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        return [_normalize_row(r) for r in rows]


def get_scheme_by_id(scheme_id: int) -> dict | None:
    """Fetches scheme by primary key ID."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = "SELECT * FROM schemes WHERE id = %s LIMIT 1"
        cursor.execute(sql, (scheme_id,))
        row = cursor.fetchone()
        return _normalize_row(row)


def get_scheme_by_external_id(external_id: str) -> dict | None:
    """Fetches scheme by external_scheme_id."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = "SELECT * FROM schemes WHERE external_scheme_id = %s LIMIT 1"
        cursor.execute(sql, (external_id,))
        row = cursor.fetchone()
        return _normalize_row(row)


def insert_scheme_rule(
    scheme_id: int,
    field_name: str,
    operator: str,
    field_value: str,
    is_mandatory: bool = True,
    raw_text: str = "",
) -> int:
    """Inserts a structured eligibility rule for a scheme."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            INSERT INTO scheme_rules (scheme_id, field_name, operator, field_value, is_mandatory, raw_condition_text)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
        """
        cursor.execute(sql, (scheme_id, field_name, operator, str(field_value), is_mandatory, raw_text))
        row = cursor.fetchone()
        conn.commit()
        return row["id"]


def get_scheme_rules(scheme_id: int) -> List[dict]:
    """Fetches all structured eligibility rules for a scheme."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = "SELECT * FROM scheme_rules WHERE scheme_id = %s ORDER BY id ASC"
        cursor.execute(sql, (scheme_id,))
        return cursor.fetchall()


get_rules_for_scheme = get_scheme_rules


def get_rules_for_schemes(scheme_ids: List[int]) -> dict:
    """Batch fetches all rules for multiple scheme IDs in a single query."""
    if not scheme_ids:
        return {}
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        placeholders = ", ".join(["%s"] * len(scheme_ids))
        sql = f"SELECT * FROM scheme_rules WHERE scheme_id IN ({placeholders}) ORDER BY scheme_id ASC, id ASC"
        cursor.execute(sql, tuple(scheme_ids))
        rows = cursor.fetchall()
        result = {sid: [] for sid in scheme_ids}
        for r in rows:
            sid = r["scheme_id"]
            if sid in result:
                result[sid].append(r)
        return result


def insert_scheme_document(
    scheme_id: int,
    document_name: str,
    is_mandatory: bool = True,
    description: str = "",
) -> int:
    """Inserts a required document for a scheme."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            INSERT INTO scheme_documents (scheme_id, document_name, is_mandatory, description)
            VALUES (%s, %s, %s, %s)
            RETURNING id
        """
        cursor.execute(sql, (scheme_id, document_name, is_mandatory, description))
        row = cursor.fetchone()
        conn.commit()
        return row["id"]


def get_scheme_documents(scheme_id: int) -> List[dict]:
    """Fetches all required documents for a scheme."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = "SELECT * FROM scheme_documents WHERE scheme_id = %s ORDER BY id ASC"
        cursor.execute(sql, (scheme_id,))
        return cursor.fetchall()


get_documents_for_scheme = get_scheme_documents


def get_documents_for_schemes(scheme_ids: List[int]) -> dict:
    """Batch fetches all documents for multiple scheme IDs in a single query."""
    if not scheme_ids:
        return {}
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        placeholders = ", ".join(["%s"] * len(scheme_ids))
        sql = f"SELECT * FROM scheme_documents WHERE scheme_id IN ({placeholders}) ORDER BY scheme_id ASC, id ASC"
        cursor.execute(sql, tuple(scheme_ids))
        rows = cursor.fetchall()
        result = {sid: [] for sid in scheme_ids}
        for r in rows:
            sid = r["scheme_id"]
            if sid in result:
                result[sid].append(r)
        return result


def update_scheme(
    scheme_id: int,
    name: str,
    description: str,
    benefits: str,
    category: str,
    government_level: str = "Central",
    state: str = "All India",
    department: str = "Ministry of Agriculture & Farmers Welfare",
    source_url: str = "https://myscheme.gov.in",
    source_name: str = "MyScheme Portal",
    application_url: str = "https://pmkisan.gov.in",
    application_method: str = "Online",
    status: str = "Active",
    verification_status: str = "unverified",
    is_demo_data: bool = True,
    last_checked_date: Optional[str] = None,
    rule_version: str = "1.0-demo",
    trust_note: Optional[str] = None,
) -> bool:
    """Updates an existing scheme by ID, preserving foreign key relationships and application references."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            sql = """
                UPDATE schemes SET
                    name = %s, description = %s, benefits = %s, category = %s,
                    government_level = %s, state = %s, department = %s,
                    source_url = %s, source_name = %s, application_url = %s,
                    application_method = %s, status = %s,
                    verification_status = %s, is_demo_data = %s, last_checked_date = %s,
                    rule_version = %s, trust_note = %s, last_updated = NOW()
                WHERE id = %s
            """
            cursor.execute(
                sql,
                (
                    name, description, benefits, category,
                    government_level, state, department,
                    source_url, source_name, application_url,
                    application_method, status,
                    verification_status, is_demo_data, last_checked_date,
                    rule_version, trust_note, scheme_id,
                ),
            )
        except Exception as exc:
            if not _is_missing_trust_column_error(exc):
                raise
            conn.rollback()
            sql_legacy = """
                UPDATE schemes SET
                    name = %s, description = %s, benefits = %s, category = %s,
                    government_level = %s, state = %s, department = %s,
                    source_url = %s, source_name = %s, application_url = %s,
                    application_method = %s, status = %s, last_updated = NOW()
                WHERE id = %s
            """
            cursor.execute(
                sql_legacy,
                (
                    name, description, benefits, category,
                    government_level, state, department,
                    source_url, source_name, application_url,
                    application_method, status, scheme_id,
                ),
            )
        conn.commit()
        return cursor.rowcount > 0


def sync_scheme_rules(scheme_id: int, rules: List[dict]) -> None:
    """Atomically replaces rules for a scheme with updated rule definitions."""
    with db_transaction() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("DELETE FROM scheme_rules WHERE scheme_id = %s", (scheme_id,))
        for r in rules:
            cursor.execute(
                """
                INSERT INTO scheme_rules (scheme_id, field_name, operator, field_value, is_mandatory, raw_condition_text)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    scheme_id,
                    r["field_name"],
                    r["operator"],
                    str(r["field_value"]),
                    bool(r.get("is_mandatory", True)),
                    r.get("raw_text") or r.get("raw_condition_text", ""),
                ),
            )


def sync_scheme_documents(scheme_id: int, documents: List[dict]) -> None:
    """Atomically replaces required documents for a scheme with updated definitions."""
    with db_transaction() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("DELETE FROM scheme_documents WHERE scheme_id = %s", (scheme_id,))
        for d in documents:
            cursor.execute(
                """
                INSERT INTO scheme_documents (scheme_id, document_name, is_mandatory, description)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    scheme_id,
                    d["document_name"],
                    bool(d.get("is_mandatory", True)),
                    d.get("description", ""),
                ),
            )


def upsert_scheme_with_details(scheme_data: Dict[str, Any]) -> int:
    """
    Atomically upserts a scheme and synchronizes its rules and required documents
    inside a single PostgreSQL transaction. Backward-compatible with pre-003 schema.
    """
    ext_id = scheme_data["external_scheme_id"]
    with db_transaction() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                INSERT INTO schemes (
                    external_scheme_id, name, description, benefits, category,
                    government_level, state, department, source_url, source_name,
                    application_url, application_method, status,
                    verification_status, is_demo_data, last_checked_date, rule_version, trust_note,
                    last_updated
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (external_scheme_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    benefits = EXCLUDED.benefits,
                    category = EXCLUDED.category,
                    government_level = EXCLUDED.government_level,
                    state = EXCLUDED.state,
                    department = EXCLUDED.department,
                    source_url = EXCLUDED.source_url,
                    source_name = EXCLUDED.source_name,
                    application_url = EXCLUDED.application_url,
                    application_method = EXCLUDED.application_method,
                    status = EXCLUDED.status,
                    verification_status = EXCLUDED.verification_status,
                    is_demo_data = EXCLUDED.is_demo_data,
                    last_checked_date = EXCLUDED.last_checked_date,
                    rule_version = EXCLUDED.rule_version,
                    trust_note = EXCLUDED.trust_note,
                    last_updated = NOW()
                RETURNING id
                """,
                (
                    ext_id,
                    scheme_data["name"],
                    scheme_data["description"],
                    scheme_data["benefits"],
                    scheme_data["category"],
                    scheme_data.get("government_level", "Central"),
                    scheme_data.get("state", "All India"),
                    scheme_data.get("department", "Government Department"),
                    scheme_data.get("source_url", "https://myscheme.gov.in"),
                    scheme_data.get("source_name", "MyScheme Portal"),
                    scheme_data.get("application_url", "https://myscheme.gov.in"),
                    scheme_data.get("application_method", "Online"),
                    scheme_data.get("status", "Active"),
                    scheme_data.get("verification_status", "unverified"),
                    bool(scheme_data.get("is_demo_data", True)),
                    scheme_data.get("last_checked_date"),
                    scheme_data.get("rule_version", "1.0-demo"),
                    scheme_data.get("trust_note"),
                ),
            )
        except Exception as exc:
            if not _is_missing_trust_column_error(exc):
                raise
            conn.rollback()
            cursor.execute(
                """
                INSERT INTO schemes (
                    external_scheme_id, name, description, benefits, category,
                    government_level, state, department, source_url, source_name,
                    application_url, application_method, status, last_updated
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (external_scheme_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    benefits = EXCLUDED.benefits,
                    category = EXCLUDED.category,
                    government_level = EXCLUDED.government_level,
                    state = EXCLUDED.state,
                    department = EXCLUDED.department,
                    source_url = EXCLUDED.source_url,
                    source_name = EXCLUDED.source_name,
                    application_url = EXCLUDED.application_url,
                    application_method = EXCLUDED.application_method,
                    status = EXCLUDED.status,
                    last_updated = NOW()
                RETURNING id
                """,
                (
                    ext_id,
                    scheme_data["name"],
                    scheme_data["description"],
                    scheme_data["benefits"],
                    scheme_data["category"],
                    scheme_data.get("government_level", "Central"),
                    scheme_data.get("state", "All India"),
                    scheme_data.get("department", "Government Department"),
                    scheme_data.get("source_url", "https://myscheme.gov.in"),
                    scheme_data.get("source_name", "MyScheme Portal"),
                    scheme_data.get("application_url", "https://myscheme.gov.in"),
                    scheme_data.get("application_method", "Online"),
                    scheme_data.get("status", "Active"),
                ),
            )

        scheme_id = cursor.fetchone()["id"]

        rules = scheme_data.get("rules")
        if isinstance(rules, list):
            cursor.execute("DELETE FROM scheme_rules WHERE scheme_id = %s", (scheme_id,))
            for r in rules:
                cursor.execute(
                    """
                    INSERT INTO scheme_rules (scheme_id, field_name, operator, field_value, is_mandatory, raw_condition_text)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        scheme_id,
                        r["field_name"],
                        r["operator"],
                        str(r["field_value"]),
                        bool(r.get("is_mandatory", True)),
                        r.get("raw_text") or r.get("raw_condition_text", ""),
                    ),
                )

        documents = scheme_data.get("documents")
        if isinstance(documents, list):
            cursor.execute("DELETE FROM scheme_documents WHERE scheme_id = %s", (scheme_id,))
            for d in documents:
                cursor.execute(
                    """
                    INSERT INTO scheme_documents (scheme_id, document_name, is_mandatory, description)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        scheme_id,
                        d["document_name"],
                        bool(d.get("is_mandatory", True)),
                        d.get("description", ""),
                    ),
                )

        return scheme_id


def delete_scheme(scheme_id: int) -> bool:
    """Deletes a scheme by primary key ID."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("DELETE FROM schemes WHERE id = %s", (scheme_id,))
        conn.commit()
        return cursor.rowcount > 0


def get_scheme_stats() -> Dict[str, Any]:
    """Returns SQL aggregate counts across schemes, categories, and verification statuses."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT
                    COUNT(*) AS total_schemes,
                    COUNT(*) FILTER (WHERE status = 'Active') AS active_schemes,
                    COUNT(*) FILTER (WHERE verification_status = 'verified' AND is_demo_data = FALSE) AS verified_schemes,
                    COUNT(*) FILTER (WHERE is_demo_data = TRUE OR verification_status != 'verified') AS unverified_or_demo_schemes
                FROM schemes
                """
            )
            totals = cursor.fetchone() or {
                "total_schemes": 0,
                "active_schemes": 0,
                "verified_schemes": 0,
                "unverified_or_demo_schemes": 0,
            }
        except Exception as exc:
            if not _is_missing_trust_column_error(exc):
                raise
            conn.rollback()
            cursor.execute(
                """
                SELECT
                    COUNT(*) AS total_schemes,
                    COUNT(*) FILTER (WHERE status = 'Active') AS active_schemes
                FROM schemes
                """
            )
            row = cursor.fetchone() or {"total_schemes": 0, "active_schemes": 0}
            totals = {
                "total_schemes": row["total_schemes"],
                "active_schemes": row["active_schemes"],
                "verified_schemes": 0,
                "unverified_or_demo_schemes": row["total_schemes"],
            }

        cursor.execute(
            """
            SELECT COALESCE(category, 'Uncategorized') AS category, COUNT(*) AS count
            FROM schemes
            WHERE status = 'Active'
            GROUP BY COALESCE(category, 'Uncategorized')
            ORDER BY count DESC, category ASC
            """
        )
        by_category = cursor.fetchall()

        return {
            "total_schemes": int(totals["total_schemes"]),
            "active_schemes": int(totals["active_schemes"]),
            "verified_schemes": int(totals.get("verified_schemes", 0)),
            "unverified_or_demo_schemes": int(totals.get("unverified_or_demo_schemes", 0)),
            "by_category": by_category,
        }
