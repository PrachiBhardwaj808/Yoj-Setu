# backend/tests/test_api_architecture.py
#
# Production test suite for Yojsetu Backend Architecture (PostgreSQL / Supabase):
# - FastAPI routing & OpenAPI surface checks (always run)
# - Connection pooling & PostgreSQL live API checks (run when DATABASE_URL is set)

import os
import sys
import time
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import app.config  # loads backend/.env
from main import app, init_database
from app.db import get_active_engine, get_connection
from app.services import auth_service
from app.dao import user_dao, scheme_dao

HAS_DATABASE_URL = bool(os.getenv("DATABASE_URL", "").strip())
requires_postgres = pytest.mark.skipif(
    not HAS_DATABASE_URL,
    reason="DATABASE_URL is not configured in backend/.env yet; live PostgreSQL API test skipped.",
)

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _ensure_db():
    if HAS_DATABASE_URL:
        init_database()


# ─── ALWAYS-RUN ROUTE & HEALTH CHECKS ─────────────────────────────────────────

def test_ping_endpoints_and_openapi_routes():
    """Verifies health endpoints and ensures all core API routes are mounted."""
    assert client.get("/api/ping").json() == "pong"
    assert client.get("/ping").json() == "pong"

    openapi = client.get("/openapi.json").json()
    paths = openapi.get("paths", {})
    for expected in (
        "/api/health/db",
        "/api/auth/login",
        "/api/auth/register",
        "/api/schemes",
        "/api/schemes/stats",
        "/api/profile/me",
        "/api/applications",
        "/api/applications/summary",
        "/api/documents",
        "/api/documents/summary",
        "/api/assistant/chat",
    ):
        assert expected in paths, f"Missing expected API path: {expected}"


def test_security_missing_and_invalid_tokens():
    """Verifies protected endpoints reject missing or malformed JWT tokens with 401."""
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/applications").status_code == 401
    assert client.get("/api/documents").status_code == 401
    assert client.post("/api/schemes/ingest").status_code == 401

    bad_headers = {"Authorization": "Bearer invalid.jwt.token"}
    assert client.get("/api/auth/me", headers=bad_headers).status_code == 401
    assert client.get("/api/profile", headers=bad_headers).status_code == 401
    assert client.post("/api/schemes/ingest", headers=bad_headers).status_code == 401


# ─── LIVE SUPABASE POSTGRESQL API TESTS ───────────────────────────────────────

@requires_postgres
def test_db_engine_and_pooling():
    """Verifies active PostgreSQL engine and low-latency pooled connection acquisition."""
    assert get_active_engine() == "postgresql"

    health = client.get("/api/health/db")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    assert health.json()["engine"] == "postgresql"

    start = time.perf_counter()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT 1 AS num")
        row = cur.fetchone()
        assert row["num"] == 1
    elapsed = time.perf_counter() - start
    assert elapsed < 2.0


@requires_postgres
def test_auth_full_lifecycle():
    """Tests registration OTP, account creation, login, /me, and onboarding completion."""
    phone = f"987{int(time.time() * 1000) % 10000000:07d}"
    formatted_phone = f"+91{phone}"

    res_otp = client.post("/api/auth/register/request-otp", json={"phone": phone})
    assert res_otp.status_code == 200
    dev_otp = res_otp.json().get("dev_otp")
    assert dev_otp is not None

    res_verify = client.post("/api/auth/register/verify-otp", json={"phone": phone, "otp": dev_otp})
    assert res_verify.status_code == 200
    vtoken = res_verify.json()["verification_token"]

    reg_payload = {
        "full_name": "API Test Citizen",
        "phone": phone,
        "email": f"citizen_{int(time.time() * 1000)}@example.com",
        "password": "SecurePassword123!",
        "verification_token": vtoken,
    }
    res_reg = client.post("/api/auth/register", json=reg_payload)
    assert res_reg.status_code == 200
    token = res_reg.json()["access_token"]
    user_id = res_reg.json()["user"]["id"]
    assert res_reg.json()["user"]["onboardingComplete"] is False

    headers = {"Authorization": f"Bearer {token}"}

    try:
        me1 = client.get("/api/auth/me", headers=headers)
        assert me1.status_code == 200
        assert me1.json()["id"] == user_id
        assert me1.json()["phone"] == formatted_phone

        res_onb = client.post("/api/auth/complete-onboarding", headers=headers)
        assert res_onb.status_code == 200
        assert res_onb.json()["onboardingComplete"] is True

        me_after = client.get("/api/auth/me", headers=headers)
        assert me_after.json()["onboardingComplete"] is True

        res_login = client.post("/api/auth/login", json={"identifier": phone, "password": "SecurePassword123!"})
        assert res_login.status_code == 200
        assert res_login.json()["user"]["onboardingComplete"] is True
    finally:
        user_dao.delete_user(user_id)


@requires_postgres
def test_profile_apis():
    """Tests GET and PUT on /api/profile and /profile with multi-user isolation."""
    phone_a = f"+919861{int(time.time() * 1000) % 1000000:06d}"
    phone_b = f"+919862{int(time.time() * 1000) % 1000000:06d}"
    user_a = user_dao.create_user("User Profile A", phone_a, f"prof_a_{int(time.time() * 1000)}@test.com", "hashA")
    user_b = user_dao.create_user("User Profile B", phone_b, f"prof_b_{int(time.time() * 1000)}@test.com", "hashB")

    token_a = auth_service.create_access_token({"sub": user_a["id"], "phone": user_a["phone"]})
    token_b = auth_service.create_access_token({"sub": user_b["id"], "phone": user_b["phone"]})
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    try:
        res_put = client.put(
            "/api/profile",
            json={
                "full_name": "User Profile A",
                "state": "Haryana",
                "district": "Karnal",
                "annual_income": 175000,
                "occupation": "Farmer",
                "education": "Post-Graduate",
            },
            headers=headers_a,
        )
        assert res_put.status_code == 200
        assert res_put.json()["profile"]["state"] == "Haryana"

        res_get = client.get("/profile", headers=headers_a)
        assert res_get.status_code == 200
        assert res_get.json()["state"] == "Haryana"
        assert res_get.json()["annual_income"] == 175000.0

        res_b = client.get("/api/profile", headers=headers_b)
        assert res_b.status_code == 200
        assert res_b.json()["state"] == ""
    finally:
        user_dao.delete_user(user_a["id"])
        user_dao.delete_user(user_b["id"])


@requires_postgres
def test_schemes_filtering_search_sorting_pagination_and_stats():
    """Tests scheme listing, filtering, search, sorting, pagination, stats, detail, and ingestion."""
    res = client.get("/api/schemes")
    assert res.status_code == 200
    schemes = res.json()
    assert len(schemes) >= 6

    res_cat = client.get("/api/schemes?category=Agriculture")
    assert res_cat.status_code == 200
    assert all(s["category"].lower() == "agriculture" for s in res_cat.json())

    res_srch = client.get("/api/schemes?search=kisan")
    assert res_srch.status_code == 200
    assert any("kisan" in s["name"].lower() for s in res_srch.json())

    res_page = client.get("/api/schemes?sort_by=name&sort_order=ASC&limit=2&offset=0")
    assert res_page.status_code == 200
    assert len(res_page.json()) <= 2

    res_stats = client.get("/api/schemes/stats")
    assert res_stats.status_code == 200
    assert res_stats.json()["active_schemes"] >= 6

    first_id = schemes[0]["id"]
    res_detail = client.get(f"/api/schemes/{first_id}")
    assert res_detail.status_code == 200
    assert "rules" in res_detail.json()
    assert "documents" in res_detail.json()

    assert client.post("/api/schemes/ingest").status_code == 401

    phone_cit = f"+919864{int(time.time() * 1000) % 1000000:06d}"
    citizen = user_dao.create_user("Citizen User", phone_cit, f"cit_{int(time.time() * 1000)}@test.com", "hashCit", role="citizen")
    cit_token = auth_service.create_access_token({"sub": citizen["id"], "phone": citizen["phone"], "role": "citizen"})

    phone = f"+919863{int(time.time() * 1000) % 1000000:06d}"
    admin_user = user_dao.create_user("Ingest Admin User", phone, f"ingest_{int(time.time() * 1000)}@test.com", "hashIngest", role="admin")
    token = auth_service.create_access_token({"sub": admin_user["id"], "phone": admin_user["phone"], "role": "admin"})
    headers = {"Authorization": f"Bearer {token}"}
    try:
        res_forbidden = client.post("/api/schemes/ingest", headers={"Authorization": f"Bearer {cit_token}"})
        assert res_forbidden.status_code == 403

        res_ingest = client.post("/api/schemes/ingest", headers=headers)
        assert res_ingest.status_code == 200
        assert res_ingest.json()["status"] == "success"
        assert res_ingest.json()["data"] >= 6
    finally:
        user_dao.delete_user(citizen["id"])
        user_dao.delete_user(admin_user["id"])


@requires_postgres
def test_single_scheme_eligibility_with_normalizer():
    """Tests POST /api/schemes/{id}/check-eligibility normalizes inputs and validates payloads."""
    pm_kisan = scheme_dao.get_scheme_by_external_id("SCH-PM-KISAN-001") or scheme_dao.get_scheme_by_id(1)
    assert pm_kisan is not None
    scheme_id = pm_kisan["id"]

    res_valid = client.post(
        f"/api/schemes/{scheme_id}/check-eligibility",
        json={
            "user_profile": {
                "occupation": "Farmer",
                "state": "Punjab",
                "annual_household_income": "1.5 lakh",
                "has_aadhaar": True,
                "has_bank_account": True,
            },
            "user_documents": ["Aadhaar Card", "Bank Account"],
        },
    )
    assert res_valid.status_code == 200
    assert res_valid.json()["status"] == "ELIGIBLE"

    assert client.post(f"/api/schemes/{scheme_id}/check-eligibility", json={"user_profile": {}}).status_code in (400, 422)
    assert client.post("/api/schemes/9999999/check-eligibility", json={"user_profile": {"occupation": "Farmer"}}).status_code == 404


@requires_postgres
def test_recommendation_api():
    """Tests /api/schemes/recommend batch evaluation."""
    res = client.post(
        "/api/schemes/recommend",
        json={
            "user_profile": {
                "occupation": "Farmer",
                "state": "Punjab",
                "annual_household_income": "150000",
                "has_aadhaar": True,
                "has_bank_account": True,
            },
            "user_documents": ["Aadhaar Card", "Bank Account"],
            "limit": 5,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_evaluated"] >= 1
    assert data["eligible_count"] >= 1


@requires_postgres
def test_application_apis_crud():
    """Tests GET, POST, PUT, PATCH, DELETE and summary for /api/applications."""
    phone = f"+919855{int(time.time() * 1000) % 1000000:06d}"
    user = user_dao.create_user("App Test User", phone, f"app_{int(time.time() * 1000)}@test.com", "hash")
    token = auth_service.create_access_token({"sub": user["id"], "phone": user["phone"]})
    headers = {"Authorization": f"Bearer {token}"}

    try:
        res_post = client.post(
            "/api/applications",
            json={"external_scheme_id": "SCH-PM-KISAN-001", "status": "planning", "metadata": {"note": "Test"}},
            headers=headers,
        )
        assert res_post.status_code == 201
        app_id = res_post.json()["application_id"]

        assert client.get(f"/api/applications/{app_id}", headers=headers).json()["status"] == "planning"
        assert client.patch(f"/api/applications/{app_id}", json={"status": "applied_by_user"}, headers=headers).json()["status"] == "applied_by_user"
        assert client.get("/api/applications/summary", headers=headers).json()["applied_by_user"] == 1
        assert len(client.get("/api/applications", headers=headers).json()) == 1
        assert client.delete(f"/api/applications/{app_id}", headers=headers).status_code == 200
        assert client.get(f"/api/applications/{app_id}", headers=headers).status_code == 404
    finally:
        user_dao.delete_user(user["id"])


@requires_postgres
def test_document_metadata_apis():
    """Tests GET, POST, PATCH, summary, DELETE for /api/documents."""
    phone = f"+919844{int(time.time() * 1000) % 1000000:06d}"
    user = user_dao.create_user("Doc Test User", phone, f"doc_{int(time.time() * 1000)}@test.com", "hash")
    token = auth_service.create_access_token({"sub": user["id"], "phone": user["phone"]})
    headers = {"Authorization": f"Bearer {token}"}

    try:
        res_post = client.post(
            "/api/documents",
            json={
                "document_type": "Aadhaar Card",
                "document_name": "aadhaar.pdf",
                "file_path": "/var/data/docs/aadhaar.pdf",
                "file_size": 102400,
                "mime_type": "application/pdf",
                "verification_status": "Yes",
            },
            headers=headers,
        )
        assert res_post.status_code == 201
        doc_id = res_post.json()["document_id"]

        assert client.get(f"/api/documents/{doc_id}", headers=headers).status_code == 200
        assert client.get("/api/documents/summary", headers=headers).json()["ready"] == 1
        assert len(client.get("/api/documents", headers=headers).json()) == 1
        assert client.delete(f"/api/documents/{doc_id}", headers=headers).status_code == 200
        assert client.get(f"/api/documents/{doc_id}", headers=headers).status_code == 404
    finally:
        user_dao.delete_user(user["id"])


@requires_postgres
def test_assistant_chat_api():
    """Tests /api/assistant/chat endpoint backed by PostgreSQL scheme catalog."""
    res1 = client.post("/api/assistant/chat", json={"message": "Tell me about kisan subsidy", "language": "en"})
    assert res1.status_code == 200
    assert "PM Kisan Samman Nidhi" in res1.json()["reply"]

    assert client.post("/api/assistant/chat", json={"message": "   "}).status_code == 400
