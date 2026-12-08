# backend/tests/test_ai_assistant.py
#
# Unit and integration tests for Stage 1 Google Gemini AI integration.

import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from main import app
from app import config
from app.services import ai_service

client = TestClient(app)


def test_get_ai_provider_defaults_to_mock_when_key_missing_or_placeholder(monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    assert isinstance(ai_service.get_ai_provider(), ai_service.MockAIProvider)

    monkeypatch.setattr(config, "GEMINI_API_KEY", "YOUR_GEMINI_API_KEY")
    assert isinstance(ai_service.get_ai_provider(), ai_service.MockAIProvider)

    monkeypatch.setattr(config, "AI_PROVIDER", "mock")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake-key-for-unit-test")
    assert isinstance(ai_service.get_ai_provider(), ai_service.MockAIProvider)


def test_get_ai_provider_returns_gemini_when_configured(monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake-key-for-unit-test")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-3.5-flash-lite")

    provider = ai_service.get_ai_provider()
    assert isinstance(provider, ai_service.GeminiAIProvider)
    assert provider.model_name == "gemini-3.5-flash-lite"


def test_gemini_provider_generates_dynamic_reply_with_history_and_language(monkeypatch):
    mock_models = MagicMock()
    mock_models.generate_content.return_value = SimpleNamespace(
        text="Students in college can explore the Post-Matric Scholarship via scholarships.gov.in."
    )
    mock_client = SimpleNamespace(models=mock_models)

    provider = ai_service.GeminiAIProvider(api_key="fake-key", model_name="gemini-3.5-flash-lite")
    monkeypatch.setattr(provider, "_get_client", lambda: mock_client)

    result = provider.generate_reply(
        message="What documents do I need for this?",
        language="hi",
        history=[
            {"role": "user", "text": "I am a college student. What scholarships can I apply for?"},
            {"role": "assistant", "text": "You can check Post-Matric Scholarship."},
        ],
        user_profile={"state": "Punjab", "occupation": "Student"},
    )

    assert result["provider"] == "gemini"
    assert result["model"] == "gemini-3.5-flash-lite"
    assert result["language"] == "hi"
    assert "Post-Matric Scholarship" in result["reply"]

    call_kwargs = mock_models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-3.5-flash-lite"
    assert len(call_kwargs["contents"]) == 3
    assert "Hindi" in call_kwargs["config"].system_instruction


def test_generate_assistant_reply_falls_back_to_mock_on_gemini_error(monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-3.5-flash-lite")

    class BrokenGemini(ai_service.GeminiAIProvider):
        def generate_reply(self, *args, **kwargs):
            raise RuntimeError("Upstream timeout")

    monkeypatch.setattr(ai_service, "get_ai_provider", lambda: BrokenGemini("fake-key", "gemini-3.5-flash-lite"))

    result = ai_service.generate_assistant_reply("How can I track my application status?", language="en")
    assert result["provider"] == "grounded_catalog"
    assert "tracker" in result["reply"].lower()


def test_assistant_chat_endpoint_uses_gemini_provider(monkeypatch):
    fake_provider = ai_service.GeminiAIProvider(api_key="fake-key", model_name="gemini-3.5-flash-lite")
    mock_models = MagicMock()
    mock_models.generate_content.return_value = SimpleNamespace(
        text="PM-KISAN provides ₹6,000 per year to eligible landholding farmer families."
    )
    monkeypatch.setattr(fake_provider, "_get_client", lambda: SimpleNamespace(models=mock_models))
    monkeypatch.setattr(ai_service, "get_ai_provider", lambda: fake_provider)

    res = client.post(
        "/api/assistant/chat",
        json={"message": "How can I apply for PM-KISAN?", "language": "en"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["provider"] == "gemini"
    assert "PM-KISAN" in body["reply"]

    res_empty = client.post("/api/assistant/chat", json={"message": "   "})
    assert res_empty.status_code == 400
