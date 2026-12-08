# backend/tests/test_tier1_core.py
#
# Comprehensive offline & mocked-DB unit/API tests for Tier 1 requirements:
# A. Eligibility engine correctness (no fabricated defaults, PASS/FAIL/UNKNOWN,
#    age boundaries, income intervals, state mismatch/missing, tri-state documents)
# B. Profile normalization & DAO preservation (nulls, false values, pre-003 compatibility)
# C. Recommendation correctness (full-dataset totals before pagination, sorting, filtering)
# D. Scheme catalogue trust & provenance (metadata, demo/needs_review, official provider)
# E. Security & authorization (401/403/200 RBAC, user isolation, JWT temp vs access,
#    SMS/OTP protections, sanitized error messages, migration 003 review)

import os
import sys
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from main import app
from app.migrations import discover_migrations
from app.dao import citizen_profile_dao, scheme_dao
from app.services.profile_normalizer import normalize_profile, parse_income_interval, parse_doc_availability
from app.services.eligibility_engine import evaluate_eligibility
from app.services.recommendation_service import generate_recommendations
from app.services.scheme_provider import MockSchemeProvider, OfficialSchemeProvider
from app.services import auth_service, sms_service

client = TestClient(app)


# ─── A & B. ELIGIBILITY & PROFILE NORMALIZATION ────────────────────────────────

def test_normalize_profile_never_invents_missing_defaults():
    norm = normalize_profile({})
    assert norm["age"] is None
    assert norm["state"] is None
    assert norm["rural_urban"] is None
    assert norm["annual_household_income"] is None
    assert norm["annual_household_income_interval"] is None
    assert norm["social_category"] is None
    assert norm["disability_status"] is None
    assert norm["bpl_status"] is None
    assert norm["minority_status"] is None
    assert norm["marital_status"] is None
    assert norm["family_size"] is None
    assert norm["children_count"] is None
    assert norm["has_aadhaar"] is None
    assert norm["has_electricity_bill"] is None
    assert norm["has_bank_account"] is None
    assert norm["has_ration_card"] is None
    assert norm["has_income_certificate"] is None
    assert norm["has_caste_certificate"] is None
    assert norm["has_disability_certificate"] is None
    assert norm["has_land_document"] is None


def test_normalize_profile_preserves_explicit_false_and_is_idempotent():
    raw = {
        "annual_household_income": "₹2.5–5 lakh",
        "age": "30",
        "state": "Punjab",
        "has_aadhaar": False,
        "has_bank_account": "No",
        "disability_status": "No",
    }
    once = normalize_profile(raw)
    twice = normalize_profile(once)
    assert once["annual_household_income_interval"] == (250000.0, 500000.0)
    assert twice["annual_household_income_interval"] == (250000.0, 500000.0)
    assert once["has_aadhaar"] is False
    assert once["has_bank_account"] is False
    assert once["disability_status"] == "No"


def test_citizen_profile_dao_preserves_nulls_even_with_pre003_db_defaults():
    serialized = citizen_profile_dao._serialize_profile_fields({"state": "Punjab", "full_name": "Test Citizen"})
    assert "rural_urban" not in serialized
    assert "annual_income" not in serialized
    assert "social_category" not in serialized

    # Simulate PostgreSQL returning pre-003 table defaults alongside raw_details._null_fields
    fake_db_row = {
        "user_id": 5,
        "full_name": "Test Citizen",
        "state": "Punjab",
        "rural_urban": "Rural",
        "annual_income": 0.0,
        "social_category": "General",
        "family_size": 1,
        "children_count": 0,
        "disability_status": "No",
        "bpl_status": "No",
        "minority_status": "No",
        "raw_details": serialized["raw_details"],
    }
    formatted = citizen_profile_dao._format_row(fake_db_row)
    assert formatted["state"] == "Punjab"
    assert formatted["rural_urban"] is None
    assert formatted["annual_income"] is None
    assert formatted["social_category"] is None
    assert formatted["family_size"] is None
    assert formatted["children_count"] is None
    assert formatted["disability_status"] is None
    assert "_null_fields" not in formatted


def test_age_boundaries_and_invalid_age_handling():
    scheme = {"id": 1, "external_scheme_id": "AGE-1", "name": "Adult Youth Scheme", "category": "Test", "benefits": "₹1000", "state": "All India"}
    rules = [
        {"field_name": "age", "operator": ">=", "field_value": "18", "is_mandatory": True},
        {"field_name": "age", "operator": "<=", "field_value": "35", "is_mandatory": True},
    ]

    assert evaluate_eligibility(scheme, rules, [], normalize_profile({"age": 18}))["status"] == "ELIGIBLE"
    assert evaluate_eligibility(scheme, rules, [], normalize_profile({"age": 35}))["status"] == "ELIGIBLE"
    assert evaluate_eligibility(scheme, rules, [], normalize_profile({"age": 17}))["status"] == "NOT_ELIGIBLE"
    assert evaluate_eligibility(scheme, rules, [], normalize_profile({"age": 36}))["status"] == "NOT_ELIGIBLE"

    missing = evaluate_eligibility(scheme, rules, [], normalize_profile({}))
    assert missing["status"] == "INSUFFICIENT_INFORMATION"
    assert "age" in missing["missing_information"]
    assert all(c["status"] == "UNKNOWN" and c["reason"] for c in missing["unknown_conditions"])

    invalid_neg = evaluate_eligibility(scheme, rules, [], normalize_profile({"age": -5}))
    assert invalid_neg["status"] == "INSUFFICIENT_INFORMATION"


def test_income_intervals_and_overlapping_ranges():
    assert parse_income_interval("₹1–2.5 lakh") == (100000.0, 250000.0)
    assert parse_income_interval("₹2.5–5 lakh") == (250000.0, 500000.0)
    assert parse_income_interval("Below ₹1 lakh") == (0.0, 100000.0)
    assert parse_income_interval("Above ₹10 lakh") == (1000000.0, None)
    assert parse_income_interval("Prefer not to say") is None

    scheme = {"id": 2, "external_scheme_id": "INC-1", "name": "Scholarship", "category": "Education", "benefits": "Tuition", "state": "All India"}
    rules = [{"field_name": "annual_household_income", "operator": "<=", "field_value": "250000", "is_mandatory": True}]

    res_pass = evaluate_eligibility(scheme, rules, [], normalize_profile({"annual_household_income": "₹1–2.5 lakh"}))
    assert res_pass["status"] == "ELIGIBLE"
    assert res_pass["passed_conditions"][0]["status"] == "PASS"

    res_overlap = evaluate_eligibility(scheme, rules, [], normalize_profile({"annual_household_income": "₹2.5–5 lakh"}))
    assert res_overlap["status"] == "INSUFFICIENT_INFORMATION"
    assert res_overlap["unknown_conditions"][0]["status"] == "UNKNOWN"

    res_fail = evaluate_eligibility(scheme, rules, [], normalize_profile({"annual_household_income": "₹5–8 lakh"}))
    assert res_fail["status"] == "NOT_ELIGIBLE"
    assert res_fail["failed_conditions"][0]["status"] == "FAIL"

    rules_15l = [{"field_name": "annual_household_income", "operator": "<=", "field_value": "1500000", "is_mandatory": True}]
    res_above = evaluate_eligibility(scheme, rules_15l, [], normalize_profile({"annual_household_income": "Above ₹10 lakh"}))
    assert res_above["status"] == "INSUFFICIENT_INFORMATION"


def test_state_specific_mismatch_match_and_missing_state():
    scheme = {"id": 3, "external_scheme_id": "ST-MH", "name": "Maharashtra Scheme", "category": "Welfare", "benefits": "Grant", "state": "Maharashtra"}

    missing_state = evaluate_eligibility(scheme, [], [], normalize_profile({}))
    assert missing_state["status"] == "INSUFFICIENT_INFORMATION"
    assert "state" in missing_state["missing_information"]
    assert missing_state["condition_results"][0]["status"] == "UNKNOWN"

    mismatch = evaluate_eligibility(scheme, [], [], normalize_profile({"state": "Punjab"}))
    assert mismatch["status"] == "NOT_ELIGIBLE"
    assert mismatch["condition_results"][0]["status"] == "FAIL"

    matched = evaluate_eligibility(scheme, [], [], normalize_profile({"state": "Maharashtra"}))
    assert matched["status"] == "ELIGIBLE"
    assert matched["condition_results"][0]["status"] == "PASS"


def test_document_unknown_vs_explicit_missing_vs_available():
    assert parse_doc_availability(None) is None
    assert parse_doc_availability("") is None
    assert parse_doc_availability("Not sure") is None
    assert parse_doc_availability("In progress") is None
    assert parse_doc_availability("No") is False
    assert parse_doc_availability(False) is False
    assert parse_doc_availability("Yes") is True
    assert parse_doc_availability(True) is True

    scheme = {"id": 4, "external_scheme_id": "DOC-1", "name": "Doc Test", "category": "General", "benefits": "Help", "state": "All India"}
    docs = [
        {"document_name": "Aadhaar Card", "is_mandatory": True},
        {"document_name": "Bank Account", "is_mandatory": True},
        {"document_name": "Income Certificate", "is_mandatory": True},
    ]

    profile = normalize_profile({
        "has_aadhaar": "Yes",
        "has_bank_account": "No",
    })
    res = evaluate_eligibility(scheme, [], docs, profile)
    by_name = {d["name"]: d for d in res["documents"]}

    assert by_name["Aadhaar Card"]["status"] == "AVAILABLE"
    assert by_name["Aadhaar Card"]["is_available"] is True
    assert by_name["Aadhaar Card"]["condition_status"] == "PASS"

    assert by_name["Bank Account"]["status"] == "MISSING"
    assert by_name["Bank Account"]["is_available"] is False
    assert by_name["Bank Account"]["condition_status"] == "FAIL"

    assert by_name["Income Certificate"]["status"] == "UNKNOWN"
    assert by_name["Income Certificate"]["is_available"] is None
    assert by_name["Income Certificate"]["condition_status"] == "UNKNOWN"
    assert res["document_readiness_status"] == "MISSING_REQUIRED"


# ─── C. RECOMMENDATION TOTALS, PAGINATION, SORTING, FILTERING ─────────────────

def test_recommendation_totals_full_dataset_with_pagination_sorting_filtering():
    mock_schemes = [
        {"id": 1, "external_scheme_id": "S1", "name": "Alpha", "category": "Health", "benefits": "B1", "state": "All India", "verification_status": "needs_review", "is_demo_data": True},
        {"id": 2, "external_scheme_id": "S2", "name": "Beta", "category": "Health", "benefits": "B2", "state": "All India", "verification_status": "needs_review", "is_demo_data": True},
        {"id": 3, "external_scheme_id": "S3", "name": "Gamma", "category": "Agriculture", "benefits": "B3", "state": "Punjab", "verification_status": "needs_review", "is_demo_data": True},
        {"id": 4, "external_scheme_id": "S4", "name": "Delta", "category": "Education", "benefits": "B4", "state": "All India", "verification_status": "needs_review", "is_demo_data": True},
    ]
    mock_rules = {
        1: [{"field_name": "annual_household_income", "operator": "<=", "field_value": "500000", "is_mandatory": True}],
        2: [{"field_name": "annual_household_income", "operator": "<=", "field_value": "200000", "is_mandatory": True}],
        3: [],
        4: [{"field_name": "age", "operator": "<=", "field_value": "25", "is_mandatory": True}],
    }
    mock_docs = {1: [], 2: [], 3: [], 4: []}

    with patch("app.services.recommendation_service.scheme_dao.get_all_schemes", return_value=mock_schemes), \
         patch("app.services.recommendation_service.scheme_dao.get_rules_for_schemes", return_value=mock_rules), \
         patch("app.services.recommendation_service.scheme_dao.get_documents_for_schemes", return_value=mock_docs):

        page1 = generate_recommendations(
            user_profile={"annual_household_income": 150000, "state": "Kerala"},
            limit=2,
            offset=0,
        )
        assert page1["total_evaluated"] == 4
        assert page1["eligible_count"] == 2
        assert page1["insufficient_information_count"] == 1
        assert page1["not_eligible_count"] == 1
        assert page1["more_to_explore_count"] == 2
        assert page1["returned_count"] == 2
        assert len(page1["recommendations"]) == 2
        assert [r["priority"] for r in page1["recommendations"]] == [1, 2]
        assert all(r["status"] == "ELIGIBLE" for r in page1["recommendations"])

        page2 = generate_recommendations(
            user_profile={"annual_household_income": 150000, "state": "Kerala"},
            limit=2,
            offset=2,
        )
        assert page2["total_evaluated"] == 4
        assert page2["eligible_count"] == 2
        assert page2["more_to_explore_count"] == 2
        assert [r["priority"] for r in page2["recommendations"]] == [3, 4]
        assert page2["recommendations"][0]["status"] == "INSUFFICIENT_INFORMATION"
        assert page2["recommendations"][1]["status"] == "NOT_ELIGIBLE"

        only_eligible = generate_recommendations(
            user_profile={"annual_household_income": 150000, "state": "Kerala"},
            status_filter="ELIGIBLE",
            sort_by="name",
            sort_order="DESC",
            limit=10,
            offset=0,
        )
        assert only_eligible["total_evaluated"] == 4
        assert only_eligible["returned_count"] == 2
        assert [r["scheme_name"] for r in only_eligible["recommendations"]] == ["Beta", "Alpha"]


# ─── D. SCHEME DATA TRUST ─────────────────────────────────────────────────────

def test_mock_schemes_carry_trust_metadata_and_official_provider_is_explicit():
    schemes = MockSchemeProvider().fetch_all_schemes()
    assert len(schemes) == 6
    for s in schemes:
        assert s["is_demo_data"] is True
        assert s["verification_status"] == "needs_review"
        assert s["source_name"]
        assert s["source_url"].startswith("https://")
        assert s["last_checked_date"]
        assert s["rule_version"]
        assert s["trust_note"]

    normalized_pre003 = scheme_dao._normalize_row({
        "id": 1,
        "external_scheme_id": "SCH-PM-KISAN-001",
        "name": "PM Kisan Samman Nidhi",
        "benefits": "₹6,000 / year",
    })
    assert normalized_pre003["verification_status"] == "needs_review"
    assert normalized_pre003["is_demo_data"] is True
    assert normalized_pre003["trust_note"]

    with pytest.raises((RuntimeError, NotImplementedError)):
        OfficialSchemeProvider(api_key="").fetch_all_schemes()


# ─── E. SECURITY, RBAC, USER ISOLATION & MIGRATION 003 ────────────────────────

def test_admin_rbac_and_temp_token_rejection():
    temp_token = auth_service.create_temp_token({"phone": "+919876543210", "purpose": "register_verification"})
    res_temp = client.get("/api/profile/me", headers={"Authorization": f"Bearer {temp_token}"})
    assert res_temp.status_code == 401

    citizen_user = {"id": 10, "full_name": "Citizen", "phone": "+919876543210", "role": "citizen", "is_active": True}
    citizen_token = auth_service.create_access_token({"sub": 10, "phone": "+919876543210", "role": "citizen"})
    with patch("app.services.auth_service.user_dao.get_user_by_id", return_value=citizen_user):
        res_cit = client.post("/api/schemes/ingest", headers={"Authorization": f"Bearer {citizen_token}"})
        assert res_cit.status_code == 403

    admin_user = {"id": 1, "full_name": "Admin", "phone": "+919876543211", "role": "admin", "is_active": True}
    admin_token = auth_service.create_access_token({"sub": 1, "phone": "+919876543211", "role": "admin"})
    with patch("app.services.auth_service.user_dao.get_user_by_id", return_value=admin_user), \
         patch("app.routers.schemes.SchemeIngestionService.ingest_schemes", return_value=6):
        res_adm = client.post("/api/schemes/ingest", headers={"Authorization": f"Bearer {admin_token}"})
        assert res_adm.status_code == 200
        assert res_adm.json()["data"] == 6


def test_user_isolation_and_sanitized_errors_offline():
    user_a = {"id": 101, "full_name": "A", "phone": "+919000000001", "role": "citizen", "is_active": True}
    token_a = auth_service.create_access_token({"sub": 101, "phone": user_a["phone"]})

    with patch("app.services.auth_service.user_dao.get_user_by_id", return_value=user_a), \
         patch("app.routers.applications.application_dao.get_application_by_id", return_value=None) as mock_get_app:
        res = client.get("/api/applications/APP-OTHER-USER", headers={"Authorization": f"Bearer {token_a}"})
        assert res.status_code == 404
        mock_get_app.assert_called_once_with("APP-OTHER-USER", 101)

    with patch("app.routers.ping.ping_db", side_effect=RuntimeError("postgres://user:secret_pw@db.internal:5432/prod")):
        res_health = client.get("/api/health/db")
        assert res_health.status_code == 503
        assert "secret_pw" not in res_health.text
        assert "postgres://" not in res_health.text


def test_sms_service_never_silently_succeeds_without_dev_mode():
    with patch("app.services.sms_service.OTP_DEV_MODE", False), \
         patch("app.services.sms_service.SMS_PROVIDER", "development"):
        with pytest.raises(RuntimeError):
            sms_service.send_otp("+919876543210", "123456")


def test_migration_003_exists_and_is_safe():
    migrations = discover_migrations()
    filenames = [m["filename"] for m in migrations]
    assert "003_tier1_scheme_trust_and_profile_nullability.sql" in filenames
    sql = next(m["sql"] for m in migrations if m["filename"] == "003_tier1_scheme_trust_and_profile_nullability.sql")
    assert "DROP TABLE" not in sql.upper()
    assert "TRUNCATE" not in sql.upper()
    assert "verification_status" in sql
    assert "ALTER COLUMN rural_urban DROP NOT NULL" in sql
