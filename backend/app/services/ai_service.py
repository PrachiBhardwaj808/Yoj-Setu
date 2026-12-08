# app/services/ai_service.py
#
# AI Provider architecture for Yoj-Setu Scheme Assistant.
# Integrates LlamaIndex RAG retrieval (Supabase pgvector) with Google Gemini (`google-genai`)
# and provides a deterministic catalog-grounded fallback when external AI is unavailable.

import logging
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from app import config
from app.dao import scheme_dao
from app.services import rag_service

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

SYSTEM_INSTRUCTION_TEMPLATE = """You are Yoj-Setu Scheme Sathi, a grounded, helpful Indian Government Schemes Assistant.

Grounding & Accuracy Rules (CRITICAL):
- Use the [Retrieved Government Scheme Records] provided in the prompt as your PRIMARY source of truth.
- NEVER invent, guess, or extrapolate eligibility rules, income limits, monetary benefits, deadlines, or required documents that are not present in the retrieved records.
- Whenever official URLs (`application_url` or `source_url`) are present in the retrieved records, include them clearly so the citizen can apply or verify officially.
- If the retrieved records do not contain the scheme the user asked about, or if the retrieved information is insufficient to answer a specific detail, clearly say so (for example: "I could not find reliable details for this in Yoj-Setu's verified scheme database. Please check the official portal at https://myscheme.gov.in.").
- Understand follow-up questions using the conversation history.
- If eligibility depends on missing citizen details (state, age, annual income, occupation, social category, housing status), ask concise clarifying questions.
- Explain clearly and concisely in {language_name} (unless the user explicitly asks for another language in their message, such as "Explain in simple Hindi")."""


def _is_valid_gemini_key(api_key: str) -> bool:
    if not api_key:
        return False
    cleaned = api_key.strip()
    if not cleaned or cleaned in ("YOUR_GEMINI_API_KEY", "CHANGE_ME"):
        return False
    return True


def _format_retrieved_context(retrieved_schemes: List[Dict[str, Any]]) -> str:
    if not retrieved_schemes:
        return "[Retrieved Government Scheme Records]\nNo matching active schemes were found in Yoj-Setu's database for this query."

    blocks = ["[Retrieved Government Scheme Records]"]
    for idx, s in enumerate(retrieved_schemes, start=1):
        blocks.append(f"--- Scheme {idx} (Relevance: {s.get('score', 'N/A')}) ---")
        blocks.append(s.get("context_text") or f"Scheme Name: {s.get('name', '')}\nBenefits: {s.get('benefits', '')}")
    return "\n\n".join(blocks)


def _retrieve_context_with_fallback(query: str) -> tuple[List[Dict[str, Any]], str]:
    """
    Attempts semantic retrieval via LlamaIndex + pgvector.
    Falls back cleanly to PostgreSQL keyword lookup if pgvector migration or embeddings are unavailable.
    """
    try:
        retrieved = rag_service.retrieve_relevant_schemes(query)
        return retrieved, "llamaindex_pgvector"
    except Exception as exc:
        logger.warning("LlamaIndex pgvector retrieval unavailable (%s); using SQL keyword fallback.", exc)

    try:
        schemes = scheme_dao.get_all_schemes(status="Active")
        if not schemes:
            return [], "none"
        rules_map = scheme_dao.get_rules_for_schemes([s["id"] for s in schemes])
        docs_map = scheme_dao.get_documents_for_schemes([s["id"] for s in schemes])

        q_lower = query.lower()
        words = [w for w in re.findall(r"\w+", q_lower) if len(w) > 2]
        matched_cat = None
        for cat_name, pat in CATEGORY_PATTERNS.items():
            if pat.search(q_lower):
                matched_cat = cat_name
                break

        scored = []
        for s in schemes:
            doc = rag_service.build_scheme_document(
                s,
                rules=rules_map.get(s["id"], []),
                documents=docs_map.get(s["id"], []),
            )
            haystack = doc.text.lower()
            hits = sum(1 for w in words if w in haystack)
            if matched_cat and matched_cat.lower() in (s.get("category") or "").lower():
                hits += 2
            if hits > 0:
                scored.append((hits, s, doc))

        scored.sort(key=lambda x: x[0], reverse=True)
        results = []
        for hits, s, doc in scored[: config.RAG_TOP_K]:
            results.append(
                {
                    "scheme_id": s["id"],
                    "external_scheme_id": s.get("external_scheme_id", ""),
                    "name": s.get("name", ""),
                    "category": s.get("category", ""),
                    "department": s.get("department", ""),
                    "benefits": s.get("benefits", ""),
                    "application_url": s.get("application_url", ""),
                    "source_url": s.get("source_url", ""),
                    "source_name": s.get("source_name", "MyScheme Portal"),
                    "score": float(hits),
                    "context_text": doc.text,
                }
            )
        return results, "sql_keyword_fallback"
    except Exception as db_exc:
        logger.warning("SQL fallback retrieval unavailable: %s", db_exc)
        return [], "none"


class BaseAIProvider(ABC):
    """Abstract base class for conversational AI providers."""

    @abstractmethod
    def generate_reply(
        self,
        message: str,
        language: str = "en",
        history: Optional[List[Dict[str, str]]] = None,
        user_profile: Optional[Dict[str, Any]] = None,
        retrieved_schemes: Optional[List[Dict[str, Any]]] = None,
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
        retrieved_schemes: Optional[List[Dict[str, Any]]] = None,
    ) -> dict:
        matched = list(retrieved_schemes or [])
        if not matched:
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

        q_lower = message.lower()
        if ELIGIBILITY_QUERY.search(q_lower):
            if matched:
                scheme_bullets = "\n".join(
                    [f"• {s['name']}: {s.get('benefits') or s.get('benefitAmount', '')} ({s.get('source_url') or 'https://myscheme.gov.in'})" for s in matched]
                )
                reply = (
                    "I can show catalogue criteria, but I cannot confirm personal eligibility. "
                    f"Review the criteria and contact the official source.\n\n{scheme_bullets}"
                )
            else:
                reply = (
                    "I cannot confirm personal eligibility. No matching scheme was found in the current "
                    "catalogue; browse the catalogue or check https://myscheme.gov.in."
                )
        elif TRACKING_QUERY.search(q_lower):
            reply = (
                "The tracker stores a private record in your account. You can mark a scheme as planning "
                "or applied; it tracks your milestones locally and does not submit official portal applications."
            )
        elif matched:
            scheme_bullets = "\n".join(
                [f"• {s['name']}: {s.get('benefits') or s.get('benefitAmount', '')} ({s.get('application_url') or s.get('source_url') or 'https://myscheme.gov.in'})" for s in matched]
            )
            reply = (
                f"Here is information from the verified scheme catalogue:\n\n{scheme_bullets}\n\n"
                "Check scheme details for documents and application steps."
            )
        else:
            reply = (
                "I could not find a matching scheme in the current catalogue. Try searching with a "
                "specific scheme name (e.g. PM-Kisan, Ayushman Bharat, PM Surya Ghar) or check https://myscheme.gov.in."
            )

        return {
            "reply": reply,
            "language": language,
            "matched_schemes": [
                {
                    "id": s.get("scheme_id") or s.get("id"),
                    "external_scheme_id": s.get("external_scheme_id", ""),
                    "name": s.get("name", ""),
                    "category": s.get("category", ""),
                    "benefits": s.get("benefits", ""),
                    "application_url": s.get("application_url", ""),
                    "source_url": s.get("source_url", ""),
                }
                for s in matched
            ],
            "provider": "grounded_catalog",
        }


class GeminiAIProvider(BaseAIProvider):
    """Google Gemini API provider using `google-genai`, grounded with LlamaIndex retrieved context."""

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
        retrieved_schemes: Optional[List[Dict[str, Any]]] = None,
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

        context_block = _format_retrieved_context(retrieved_schemes or [])
        profile_block = ""
        if user_profile and isinstance(user_profile, dict):
            summary_parts = [
                f"{k}: {v}"
                for k, v in user_profile.items()
                if v not in (None, "", [])
                and k in (
                    "state",
                    "age",
                    "gender",
                    "occupation",
                    "social_category",
                    "annual_income",
                    "annual_household_income",
                    "education",
                    "rural_urban",
                    "bpl_status",
                )
            ]
            if summary_parts:
                profile_block = f"\n[Citizen Profile Context: {', '.join(summary_parts)}]"

        prompt_text = f"{context_block}{profile_block}\n\n[User Question]\n{message}"
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=prompt_text)]))
        return contents

    def generate_reply(
        self,
        message: str,
        language: str = "en",
        history: Optional[List[Dict[str, str]]] = None,
        user_profile: Optional[Dict[str, Any]] = None,
        retrieved_schemes: Optional[List[Dict[str, Any]]] = None,
    ) -> dict:
        from google.genai import types

        lang_name = LANGUAGE_NAMES.get((language or "en").lower(), "English")
        system_instruction = SYSTEM_INSTRUCTION_TEMPLATE.format(language_name=lang_name)
        contents = self._build_contents(
            message=message,
            history=history,
            user_profile=user_profile,
            retrieved_schemes=retrieved_schemes,
        )

        client = self._get_client()
        response = client.models.generate_content(
            model=self.model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.3,
                max_output_tokens=1024,
            ),
        )
        reply_text = (getattr(response, "text", None) or "").strip()
        if not reply_text:
            raise RuntimeError("Gemini returned an empty response.")

        schemes_list = retrieved_schemes or []
        return {
            "reply": reply_text,
            "language": language,
            "matched_schemes": [
                {
                    "id": s.get("scheme_id"),
                    "external_scheme_id": s.get("external_scheme_id", ""),
                    "name": s.get("name", ""),
                    "category": s.get("category", ""),
                    "benefits": s.get("benefits", ""),
                    "application_url": s.get("application_url", ""),
                    "source_url": s.get("source_url", ""),
                    "source_name": s.get("source_name", "MyScheme Portal"),
                    "score": s.get("score"),
                }
                for s in schemes_list
            ],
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
    Executes the RAG flow:
    1. Retrieve relevant schemes via LlamaIndex + pgvector (or SQL fallback if unmigrated)
    2. Pass retrieved scheme records, history, and profile context to Gemini (or Mock fallback)
    3. Return grounded reply with matched scheme sources and official URLs.
    """
    retrieved_schemes, retrieval_source = _retrieve_context_with_fallback(message)
    provider = get_ai_provider()
    try:
        result = provider.generate_reply(
            message=message,
            language=language,
            history=history,
            user_profile=user_profile,
            retrieved_schemes=retrieved_schemes,
        )
        result["retrieval_source"] = retrieval_source
        return result
    except Exception as exc:
        logger.error("AI provider '%s' failed: %s", type(provider).__name__, exc)
        if not isinstance(provider, MockAIProvider):
            fallback = MockAIProvider().generate_reply(
                message=message,
                language=language,
                history=history,
                user_profile=user_profile,
                retrieved_schemes=retrieved_schemes,
            )
            fallback["retrieval_source"] = retrieval_source
            return fallback
        raise
