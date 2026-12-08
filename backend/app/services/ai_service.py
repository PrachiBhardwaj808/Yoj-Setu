# app/services/ai_service.py
#
# AI Provider architecture for Yoj-Setu Scheme Assistant.
# Separates Google Gemini API integration from the deterministic mock fallback provider.
# Note: Stage 1 provides direct conversational LLM integration; Stage 2 will add full RAG retrieval.

import logging
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from app import config
from app.dao import scheme_dao

logger = logging.getLogger(__name__)

LANGUAGE_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "pa": "Punjabi",
    "bn": "Bengali",
    "mr": "Marathi",
    "ta": "Tamil",
    "te": "Telugu",
    "gu": "Gujarati",
    "kn": "Kannada",
    "ml": "Malayalam",
}

CATEGORY_PATTERNS = {
    "Agriculture": re.compile(r"farm|agri|kisan|crop|land|किसान|ਖੇਤੀ|कृषि|शेतकरी|విவசாயി|రైతు|ખેડૂત|ರೈತ", re.I),
    "Health": re.compile(r"health|hospital|insurance|ayushman|medical|doctor|स्वास्थ्य|सेहत|স্বাস্থ্য|ஆரோக்கியம்", re.I),
    "Housing": re.compile(r"house|housing|ghar|awas|solar|roof|rooftop|pmay|surya|आवास|घर|ਮਕਾਨ", re.I),
    "Education": re.compile(r"scholarship|education|study|school|college|degree|छात्रवृत्ति|ਪੜ੍ਹਾਈ", re.I),
    "Employment": re.compile(r"employment|job|work|mgnrega|wage|rural employment|मनरेगा|रोजगार", re.I),
}

ELIGIBILITY_QUERY = re.compile(r"eligible|eligibility|qualify|पात्र|योग्य|ਯੋਗ|যোগ্য|தகுதி|అర్హత|પાત્ર", re.I)
TRACKING_QUERY = re.compile(r"track|status|application|check my|आवेदन|स्थिति|ਅਰਜ਼ੀ|ਸਥਿਤੀ|আবেদন", re.I)

SYSTEM_INSTRUCTION_TEMPLATE = """You are Yoj-Setu Scheme Sathi, a helpful, accurate, and empathetic Indian Government Schemes Assistant.

Guidelines:
- Answer questions clearly and conversationally about Indian Central and State government welfare schemes, eligibility criteria, benefits, required documents, and application procedures.
- Understand follow-up questions using the conversation history.
- If the user's question is ambiguous or depends on personal details (such as state, age, income, occupation, or category), ask concise clarifying questions.
- Do not fabricate specific deadlines, monetary amounts, or official portal URLs if you are not certain; advise the citizen to verify on official government portals (such as myscheme.gov.in).
- Keep explanations easy to understand for everyday citizens.
- Preferred response language: {language_name} (unless the user explicitly asks for another language in their message)."""


def _is_valid_gemini_key(api_key: str) -> bool:
    if not api_key:
        return False
    cleaned = api_key.strip()
    if not cleaned or cleaned in ("YOUR_GEMINI_API_KEY", "CHANGE_ME"):
        return False
    return True


class BaseAIProvider(ABC):
    """Abstract base class for conversational AI providers."""

    @abstractmethod
    def generate_reply(
        self,
        message: str,
        language: str = "en",
        history: Optional[List[Dict[str, str]]] = None,
        user_profile: Optional[Dict[str, Any]] = None,
    ) -> dict:
        """Generates a structured assistant reply dict."""
        raise NotImplementedError


class MockAIProvider(BaseAIProvider):
    """Deterministic catalog-matching fallback provider for development or offline resilience."""

    def generate_reply(
        self,
        message: str,
        language: str = "en",
        history: Optional[List[Dict[str, str]]] = None,
        user_profile: Optional[Dict[str, Any]] = None,
    ) -> dict:
        try:
            schemes = scheme_dao.get_all_schemes()
        except Exception as exc:
            logger.warning("Scheme catalog unavailable for mock fallback: %s", exc)
            schemes = []

        q_lower = message.lower()

        matched_cat = None
        for cat_name, pat in CATEGORY_PATTERNS.items():
            if pat.search(q_lower):
                matched_cat = cat_name
                break

        matched = []
        for s in schemes:
            name = s.get("name", "")
            desc = s.get("description", "")
            cat = s.get("category", "")
            benefits = s.get("benefits", "") or s.get("benefitAmount", "")
            text = f"{name} {desc} {cat} {benefits}".lower()

            if q_lower in text or any(word in text for word in q_lower.split() if len(word) > 3):
                matched.append(s)
            elif matched_cat and cat and cat.lower() == matched_cat.lower():
                matched.append(s)

        matched = matched[:4]

        if ELIGIBILITY_QUERY.search(q_lower):
            if matched:
                scheme_bullets = "\n".join(
                    [f"• {s['name']}: {s.get('benefits') or s.get('benefitAmount', '')}" for s in matched]
                )
                reply = (
                    "I can show catalogue criteria, but I cannot confirm personal eligibility. "
                    f"Review the criteria and contact the official source.\n\n{scheme_bullets}"
                )
            else:
                reply = (
                    "I cannot confirm personal eligibility. No matching scheme was found in the current "
                    "catalogue; browse the catalogue or check an official scheme source."
                )
        elif TRACKING_QUERY.search(q_lower):
            reply = (
                "The tracker stores a private record in your account. You can mark a scheme as planning "
                "or applied; it tracks your milestones locally and does not submit official portal applications."
            )
        elif matched:
            scheme_bullets = "\n".join(
                [f"• {s['name']}: {s.get('benefits') or s.get('benefitAmount', '')}" for s in matched]
            )
            reply = (
                f"Here is information from the verified scheme catalogue:\n\n{scheme_bullets}\n\n"
                "Check scheme details for documents and application steps."
            )
        else:
            reply = (
                "I could not find a matching scheme in the current catalogue. Try searching with a "
                "specific scheme name (e.g. PM-Kisan, Ayushman Bharat, PM Surya Ghar) or category."
            )

        return {
            "reply": reply,
            "language": language,
            "matched_schemes": [
                {
                    "id": s["id"],
                    "name": s["name"],
                    "category": s.get("category", ""),
                    "benefits": s.get("benefits", ""),
                }
                for s in matched
            ],
            "provider": "grounded_catalog",
        }


class GeminiAIProvider(BaseAIProvider):
    """Google Gemini API provider using the official `google-genai` SDK."""

    def __init__(self, api_key: str, model_name: str):
        self.api_key = api_key
        self.model_name = model_name
        self._client = None

    def _get_client(self):
        if self._client is None:
            from google import genai
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def _build_contents(
        self,
        message: str,
        history: Optional[List[Dict[str, str]]] = None,
        user_profile: Optional[Dict[str, Any]] = None,
    ):
        from google.genai import types

        contents = []
        if history:
            for turn in history[-10:]:
                text = str(turn.get("text") or turn.get("content") or "").strip()
                if not text:
                    continue
                sender = str(turn.get("role") or turn.get("sender") or "user").lower()
                role = "model" if sender in ("assistant", "model", "bot") else "user"
                contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))

        prompt_text = message
        if user_profile and isinstance(user_profile, dict):
            summary_parts = [
                f"{k}: {v}"
                for k, v in user_profile.items()
                if v not in (None, "", []) and k in ("state", "age", "gender", "occupation", "social_category", "annual_income", "annual_household_income", "education")
            ]
            if summary_parts:
                prompt_text = f"[Citizen Profile Context: {', '.join(summary_parts)}]\n\nQuestion: {message}"

        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=prompt_text)]))
        return contents

    def generate_reply(
        self,
        message: str,
        language: str = "en",
        history: Optional[List[Dict[str, str]]] = None,
        user_profile: Optional[Dict[str, Any]] = None,
    ) -> dict:
        from google.genai import types

        lang_name = LANGUAGE_NAMES.get((language or "en").lower(), "English")
        system_instruction = SYSTEM_INSTRUCTION_TEMPLATE.format(language_name=lang_name)
        contents = self._build_contents(message=message, history=history, user_profile=user_profile)

        client = self._get_client()
        response = client.models.generate_content(
            model=self.model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.4,
                max_output_tokens=1024,
            ),
        )
        reply_text = (getattr(response, "text", None) or "").strip()
        if not reply_text:
            raise RuntimeError("Gemini returned an empty response.")

        return {
            "reply": reply_text,
            "language": language,
            "matched_schemes": [],
            "provider": "gemini",
            "model": self.model_name,
        }


def get_ai_provider() -> BaseAIProvider:
    """Returns the active AI provider based on backend environment configuration."""
    provider_name = (config.AI_PROVIDER or "mock").strip().lower()
    if provider_name == "gemini":
        if _is_valid_gemini_key(config.GEMINI_API_KEY):
            return GeminiAIProvider(api_key=config.GEMINI_API_KEY, model_name=config.GEMINI_MODEL)
        logger.warning(
            "AI_PROVIDER=gemini is configured, but GEMINI_API_KEY is missing or still a placeholder. "
            "Falling back to mock catalog provider."
        )
    return MockAIProvider()


def generate_assistant_reply(
    message: str,
    language: str = "en",
    history: Optional[List[Dict[str, str]]] = None,
    user_profile: Optional[Dict[str, Any]] = None,
) -> dict:
    """
    Generates an assistant response using the configured AI provider,
    falling back safely to MockAIProvider if Gemini fails.
    """
    provider = get_ai_provider()
    try:
        return provider.generate_reply(
            message=message,
            language=language,
            history=history,
            user_profile=user_profile,
        )
    except Exception as exc:
        logger.error("AI provider '%s' failed: %s", type(provider).__name__, exc)
        if not isinstance(provider, MockAIProvider):
            return MockAIProvider().generate_reply(
                message=message,
                language=language,
                history=history,
                user_profile=user_profile,
            )
        raise
