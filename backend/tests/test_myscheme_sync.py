# backend/tests/test_myscheme_sync.py
#
# Tests for Official myScheme API integration, pagination, sync logging,
# inactive scheme detection, admin-only RBAC, and migration 005 SQL.

import os
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from main import app
from app.services import auth_service, scheme_ingestion_service
from app.services.scheme_provider import OfficialSchemeProvider

client = TestClient(app)


def test_official_myscheme_provider_requires_api_key():
    provider = OfficialSchemeProvider(api_key="")
    with pytest.raises(RuntimeError, match="MYSCHEME_API_KEY"):
        provider.fetch_all_schemes()


def test_official_myscheme_provider_pagination_and_details(monkeypatch):
    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self):
            return self._payload

    captured_headers = []

    class FakeHttpxClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, params=None, headers=None):
            captured_headers.append(headers or {})
            if "/search/v6/schemes" in url:
                offset = (params or {}).get("from", 0)
                if offset == 0:
                    return FakeResponse(
                        200,
                        {
                            "data": {
                                "hits": {
                                    "items": [
                                        {
                                            "fields": {
                                                "slug": "pm-vishwakarma",
                                                "schemeName": "PM Vishwakarma Yojana",
                                                "briefDescription": "Support for traditional artisans and craftspeople.",
                                                "schemeCategory": [{"categoryName": "Skill Development"}],
                                                "nodalMinistryName": "Ministry of MSME",
                                                "level": "Central",
                                            }
                                        }
                                    ]
                                }
                            }
                        },
                    )
                return FakeResponse(200, {"data": {"hits": {"items": []}}})

            if "/schemes/v6/public/schemes/pm-vishwakarma" in url:
                return FakeResponse(
                    200,
                    {
                        "data": {
                            "en": {
                                "basicDetails": {"schemeName": "PM Vishwakarma Yojana"},
                                "schemeContent": {
                                    "briefDescription": "Collateral-free credit support and toolkit incentive for artisans.",
                                    "benefits": "Up to ₹3 lakh collateral-free loan + ₹15,000 toolkit grant",
                                    "applicationUrl": "https://pmvishwakarma.gov.in",
                                },
                                "documents_required": [
                                    {"documentName": "Aadhaar Card", "isMandatory": True, "description": "e-KYC"}
                                ],
                            }
                        }
                    },
                )
            return FakeResponse(404, {})

    monkeypatch.setattr("app.services.scheme_provider.httpx.Client", FakeHttpxClient)

    provider = OfficialSchemeProvider(base_url="https://api.myscheme.gov.in", api_key="test-myscheme-key", page_size=1)
    schemes = provider.fetch_all_schemes()

    assert len(schemes) == 1
    s = schemes[0]
    assert s["external_scheme_id"] == "MYSCHEME-pm-vishwakarma"
    assert s["name"] == "PM Vishwakarma Yojana"
    assert "₹3 lakh" in s["benefits"]
    assert s["application_url"] == "https://pmvishwakarma.gov.in"
    assert s["source_name"] == "myScheme Official API"
    assert s["documents"][0]["document_name"] == "Aadhaar Card"
    assert all(h.get("x-api-key") == "test-myscheme-key" for h in captured_headers)


def test_sync_schemes_logs_counts_and_marks_missing_inactive(monkeypatch):
    existing_rows = [
        {
            "id": 1,
            "external_scheme_id": "MYSCHEME-old-scheme",
            "name": "Old Scheme",
            "description": "Old",
            "benefits": "Old",
            "category": "General",
            "government_level": "Central",
            "state": "All India",
            "department": "Dept",
            "source_url": "https://myscheme.gov.in",
            "source_name": "myScheme Official API",
            "application_url": "https://myscheme.gov.in",
            "application_method": "Online",
            "status": "Active",
        }
    ]
    updated_inactive_calls = []
    log_calls = []

    class FakeProvider:
        def fetch_all_schemes(self):
            return [
                {
                    "external_scheme_id": "MYSCHEME-new-scheme",
                    "name": "New Official Scheme",
                    "description": "Desc",
                    "benefits": "Benefit",
                    "category": "Education",
                    "status": "Active",
                }
            ]

    monkeypatch.setattr("app.services.scheme_ingestion_service.config.SCHEME_PROVIDER", "official")
    monkeypatch.setattr("app.services.scheme_ingestion_service.get_scheme_provider", lambda: FakeProvider())
    monkeypatch.setattr(scheme_ingestion_service.scheme_dao, "get_all_schemes", lambda status=None: existing_rows)
    monkeypatch.setattr(scheme_ingestion_service.scheme_dao, "upsert_scheme_with_details", lambda s: 2)
    monkeypatch.setattr(
        scheme_ingestion_service.scheme_dao,
        "update_scheme",
        lambda **kwargs: updated_inactive_calls.append(kwargs) or True,
    )
    monkeypatch.setattr(scheme_ingestion_service.scheme_sync_dao, "create_sync_log", lambda **kw: 99)
    monkeypatch.setattr(
        scheme_ingestion_service.scheme_sync_dao,
        "complete_sync_log",
        lambda **kw: log_calls.append(kw),
    )
    monkeypatch.setattr("app.services.rag_service.sync_scheme_embeddings", lambda scheme_ids=None: {"indexed": 2})

    res = scheme_ingestion_service.sync_schemes(triggered_by="admin:1", mark_missing_inactive=True)
    assert res["inserted"] == 1
    assert res["updated"] == 0
    assert res["deactivated"] == 1
    assert res["indexed"] == 2
    assert updated_inactive_calls[0]["status"] == "Inactive"
    assert log_calls[-1]["status"] == "success"


def test_admin_sync_endpoints_enforce_rbac(monkeypatch):
    citizen_user = {"id": 10, "full_name": "Citizen", "phone": "+919999999999", "role": "citizen"}
    admin_user = {"id": 1, "full_name": "Admin", "phone": "+918888888888", "role": "admin"}

    # 1. Unauthenticated -> 401
    assert client.post("/api/schemes/sync").status_code == 401
    assert client.get("/api/schemes/sync/status").status_code == 401

    # 2. Citizen -> 403 Forbidden
    app.dependency_overrides[auth_service.get_current_user] = lambda: citizen_user
    try:
        assert client.post("/api/schemes/sync").status_code == 403
        assert client.get("/api/schemes/sync/status").status_code == 403
        assert client.post("/api/schemes/sync/retry-indexing").status_code == 403
    finally:
        app.dependency_overrides.clear()

    # 3. Admin -> 200 OK
    app.dependency_overrides[auth_service.get_current_user] = lambda: admin_user
    monkeypatch.setattr(
        "app.routers.schemes.sync_schemes",
        lambda triggered_by, mark_missing_inactive: {"status": "success", "inserted": 1, "updated": 0},
    )
    monkeypatch.setattr(
        "app.routers.schemes.scheme_sync_dao.get_sync_status_summary",
        lambda: {"active_schemes": 6, "indexed_schemes": 6, "recent_runs": []},
    )
    try:
        assert client.post("/api/schemes/sync").status_code == 200
        assert client.get("/api/schemes/sync/status").json()["active_schemes"] == 6
    finally:
        app.dependency_overrides.clear()


def test_migration_005_sql_valid():
    path = os.path.join(BACKEND_DIR, "migrations", "005_chatbot_memory_and_sync_logs.sql")
    assert os.path.isfile(path)
    with open(path, "r", encoding="utf-8") as fh:
        sql = fh.read()
    assert "chat_conversations" in sql
    assert "chat_messages" in sql
    assert "scheme_sync_logs" in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql
