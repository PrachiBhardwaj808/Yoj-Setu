# backend/tests/test_demo_otp.py
#
# Tests for Demo OTP mode (OTP_DEMO_MODE=true, fixed demo OTP: 123456).

import os
import sys
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from main import app
from app import config
from app.services import otp_service

client = TestClient(app)


def test_demo_otp_generation_skips_sms_and_returns_123456(monkeypatch):
    monkeypatch.setattr(config, "OTP_DEMO_MODE", True)
    monkeypatch.setattr(config, "OTP_DEMO_CODE", "123456")

    sms_called = []
    inserted = []

    monkeypatch.setattr("app.services.otp_service.sms_service.send_otp", lambda *a, **kw: sms_called.append(a))
    monkeypatch.setattr("app.services.otp_service.otp_dao.get_latest_otp", lambda phone, purpose: None)
    monkeypatch.setattr(
        "app.services.otp_service.otp_dao.insert_otp",
        lambda **kw: inserted.append(kw) or 1,
    )

    res = otp_service.generate_and_send_otp("9876543210", purpose="REGISTER")
    assert res["demo_mode"] is True
    assert res["dev_otp"] == "123456"
    assert res["message"] == "Demo OTP: 123456"
    assert sms_called == [], "External SMS service must NOT be called in demo mode"
    assert len(inserted) == 1
    assert inserted[0]["phone"] == "+919876543210"


def test_demo_otp_verification_accepts_123456_and_rejects_wrong_or_expired(monkeypatch):
    monkeypatch.setattr(config, "OTP_DEMO_MODE", True)
    monkeypatch.setattr(config, "OTP_DEMO_CODE", "123456")

    phone = "+919876543210"
    demo_hash = otp_service._hash_otp(phone, "123456")
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    record = {
        "id": 10,
        "phone": phone,
        "otp_hash": demo_hash,
        "purpose": "REGISTER",
        "expires_at": now_utc + timedelta(minutes=5),
        "attempts": 0,
        "verified": False,
        "created_at": now_utc,
    }

    monkeypatch.setattr("app.services.otp_service.otp_dao.get_latest_otp", lambda p, pur: record)
    monkeypatch.setattr("app.services.otp_service.otp_dao.increment_attempts", lambda oid: None)
    verified_ids = []
    monkeypatch.setattr("app.services.otp_service.otp_dao.mark_verified", lambda oid: verified_ids.append(oid))

    # Wrong OTP must be rejected by backend
    with pytest.raises(ValueError, match="Incorrect OTP"):
        otp_service.verify_otp("9876543210", "654321", purpose="REGISTER")

    # Correct demo OTP succeeds
    ok = otp_service.verify_otp("9876543210", "123456", purpose="REGISTER")
    assert ok["verified"] is True
    assert verified_ids == [10]

    # Expired demo OTP is rejected
    expired_record = {**record, "expires_at": now_utc - timedelta(minutes=1)}
    monkeypatch.setattr("app.services.otp_service.otp_dao.get_latest_otp", lambda p, pur: expired_record)
    with pytest.raises(ValueError, match="expired"):
        otp_service.verify_otp("9876543210", "123456", purpose="REGISTER")


def test_demo_otp_endpoints_register_and_login(monkeypatch):
    monkeypatch.setattr(config, "OTP_DEMO_MODE", True)
    monkeypatch.setattr(config, "OTP_DEMO_CODE", "123456")

    otp_rows = {}
    fake_user = {
        "id": 42,
        "full_name": "Demo Citizen",
        "phone": "+919876543210",
        "email": None,
        "role": "citizen",
        "onboarding_complete": False,
    }

    def fake_insert_otp(**kw):
        otp_rows[(kw["phone"], kw["purpose"])] = {
            "id": 1,
            "phone": kw["phone"],
            "otp_hash": kw["otp_hash"],
            "purpose": kw["purpose"],
            "expires_at": kw["expires_at"],
            "attempts": 0,
            "verified": False,
            "created_at": kw["created_at"],
        }
        return 1

    monkeypatch.setattr("app.services.otp_service.otp_dao.get_latest_otp", lambda p, pur: otp_rows.get((p, pur)))
    monkeypatch.setattr("app.services.otp_service.otp_dao.insert_otp", fake_insert_otp)
    monkeypatch.setattr("app.services.otp_service.otp_dao.increment_attempts", lambda oid: None)
    monkeypatch.setattr(
        "app.services.otp_service.otp_dao.mark_verified",
        lambda oid: [r.__setitem__("verified", True) for r in otp_rows.values()],
    )

    # 1. Registration OTP request & verify
    monkeypatch.setattr("app.routers.auth.user_dao.get_user_by_phone", lambda p: None)
    r_req = client.post("/api/auth/register/request-otp", json={"phone": "9876543210"})
    assert r_req.status_code == 200
    assert r_req.json()["dev_otp"] == "123456"
    assert r_req.json()["demo_mode"] is True

    r_bad = client.post("/api/auth/register/verify-otp", json={"phone": "9876543210", "otp": "000000"})
    assert r_bad.status_code == 400

    r_ok = client.post("/api/auth/register/verify-otp", json={"phone": "9876543210", "otp": "123456"})
    assert r_ok.status_code == 200
    assert r_ok.json().get("verification_token")

    # 2. Login OTP request & verify
    monkeypatch.setattr("app.routers.auth.user_dao.get_user_by_phone", lambda p: fake_user)
    l_req = client.post("/api/auth/login/request-otp", json={"phone": "9876543210"})
    assert l_req.status_code == 200
    assert l_req.json()["dev_otp"] == "123456"

    l_ok = client.post("/api/auth/login/verify-otp", json={"phone": "9876543210", "otp": "123456"})
    assert l_ok.status_code == 200
    assert l_ok.json().get("access_token")
