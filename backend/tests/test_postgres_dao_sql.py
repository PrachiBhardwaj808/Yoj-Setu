# backend/tests/test_postgres_dao_sql.py
#
# Unit tests verifying PostgreSQL SQL query generation, parameter binding,
# connection wrapper behavior, and migration runner logic without requiring live credentials.

import os
import sys
from unittest.mock import patch

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.dao import (
    user_dao,
    otp_dao,
    scheme_dao,
    citizen_profile_dao,
    application_dao,
    user_document_dao,
)
from app.migrations import run_migrations, discover_migrations


class _FakeCursor:
    def __init__(self, handler):
        self.handler = handler
        self.rowcount = 1
        self._result = []

    def execute(self, sql, params=None):
        self.handler.recorded.append((sql, params))
        res = self.handler.next_result(sql, params)
        self._result = res if isinstance(res, list) else ([res] if res is not None else [])

    def fetchone(self):
        return self._result[0] if self._result else None

    def fetchall(self):
        return list(self._result)


class _FakeConn:
    def __init__(self, responder=None):
        self.recorded = []
        self.responder = responder
        self.committed = 0
        self.rolled_back = 0
        self.closed = False

    def cursor(self, dictionary=True):
        return _FakeCursor(self)

    def next_result(self, sql, params):
        if self.responder:
            return self.responder(sql, params)
        return {"id": 1}

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.rollback()
        self.close()
        return False


def test_user_dao_uses_postgresql_returning_and_closes():
    fake = _FakeConn(lambda sql, p: {"id": 42, "full_name": "Test", "phone": "+919876543210"})
    with patch("app.dao.user_dao.get_connection", return_value=fake):
        created = user_dao.create_user("Test", "9876543210", "a@b.com", "hash")
        assert created["id"] == 42
        assert fake.closed is True
        sql, _ = fake.recorded[0]
        assert "RETURNING *" in sql
        assert fake.committed == 1


def test_otp_dao_uses_returning_id():
    fake = _FakeConn(lambda sql, p: {"id": 77})
    with patch("app.dao.otp_dao.get_connection", return_value=fake):
        otp_id = otp_dao.insert_otp("+919876543210", "hash", "REGISTER", "2026-01-01T00:00:00Z")
        assert otp_id == 77
        assert fake.closed is True
        assert "RETURNING id" in fake.recorded[0][0]


def test_scheme_dao_filtering_search_pagination_and_upsert_transaction():
    fake = _FakeConn(lambda sql, p: [{"id": 1, "name": "PM Kisan", "benefits": "6000", "category": "Agriculture"}])
    with patch("app.dao.scheme_dao.get_connection", return_value=fake):
        rows = scheme_dao.get_all_schemes(
            category="Agriculture",
            state="Punjab",
            search="kisan",
            sort_by="name",
            sort_order="DESC",
            limit=5,
            offset=10,
        )
        assert len(rows) == 1
        sql, params = fake.recorded[0]
        assert "ILIKE" in sql
        assert "ORDER BY name DESC" in sql
        assert "LIMIT %s OFFSET %s" in sql
        assert params[-2:] == (5, 10)

    tx_fake = _FakeConn(lambda sql, p: {"id": 10})
    with patch("app.dao.scheme_dao.db_transaction", return_value=tx_fake):
        sid = scheme_dao.upsert_scheme_with_details({
            "external_scheme_id": "SCH-1",
            "name": "Test Scheme",
            "description": "Desc",
            "benefits": "1000",
            "category": "Health",
            "rules": [{"field_name": "age", "operator": ">=", "field_value": "18"}],
            "documents": [{"document_name": "Aadhaar Card"}],
        })
        assert sid == 10
        assert any("ON CONFLICT (external_scheme_id) DO UPDATE" in s for s, _ in tx_fake.recorded)


def test_citizen_profile_dao_uses_jsonb_on_conflict():
    fake = _FakeConn(lambda sql, p: {"user_id": 5, "state": "Punjab", "annual_income": 150000, "raw_details": {"custom": "val"}})
    with patch("app.dao.citizen_profile_dao.get_connection", return_value=fake):
        prof = citizen_profile_dao.upsert_profile(5, {"state": "Punjab", "annual_income": 150000, "custom": "val"})
        assert prof["custom"] == "val"
        sql, _ = fake.recorded[0]
        assert "ON CONFLICT (user_id) DO UPDATE" in sql
        assert "%s::jsonb" in sql


def test_application_and_document_daos_use_cast_text():
    fake_app = _FakeConn(lambda sql, p: {"application_id": "APP-1", "metadata": {"note": "x"}})
    with patch("app.dao.application_dao.get_connection", return_value=fake_app):
        app_row = application_dao.get_application_by_id("APP-1", 5)
        assert app_row["metadata"]["note"] == "x"
        assert "CAST(a.id AS TEXT)" in fake_app.recorded[0][0]
        assert "CAST(a.id AS CHAR)" not in fake_app.recorded[0][0]

    fake_doc = _FakeConn(lambda sql, p: {"document_id": "DOC-1", "metadata": {"k": "v"}})
    with patch("app.dao.user_document_dao.get_connection", return_value=fake_doc):
        doc_row = user_document_dao.get_document_by_id("DOC-1", 5)
        assert doc_row["metadata"]["k"] == "v"
        assert "CAST(id AS TEXT)" in fake_doc.recorded[0][0]
        assert "CAST(id AS CHAR)" not in fake_doc.recorded[0][0]


def test_migration_runner_applies_pending_and_skips_applied():
    all_migrations = discover_migrations()
    assert len(all_migrations) >= 2

    # Pretend 001 is already applied with matching checksum, 002 is pending
    first = all_migrations[0]

    def responder(sql, params):
        if "FROM schema_migrations" in sql and "SELECT" in sql:
            return [{"version": first["version"], "filename": first["filename"], "checksum": first["checksum"]}]
        return None

    fake = _FakeConn(responder)
    with patch("app.migrations.get_connection", return_value=fake):
        applied = run_migrations()
        assert first["filename"] not in applied
        assert "002_rls_security.sql" in applied
        assert any("pg_advisory_lock" in s for s, _ in fake.recorded)
        assert any("pg_advisory_unlock" in s for s, _ in fake.recorded)
