# backend/tests/test_llamaindex_rag.py
#
# Comprehensive tests for LlamaIndex RAG integration:
# - Document conversion & metadata preservation (schemes + rules + documents)
# - SentenceSplitter chunking & VectorStoreIndex semantic retrieval (English + Hindi)
# - Embedding synchronization, duplicate prevention, change detection, and inactive exclusion
# - PGVectorStore configuration & 003_llamaindex_pgvector.sql migration validation
# - Gemini answer generation grounded in retrieved scheme context & insufficient-info handling

import math
import os
import re
import sys
from types import SimpleNamespace
from typing import List
from unittest.mock import MagicMock

from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.vector_stores.simple import SimpleVectorStore

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import config
from app.services import ai_service, rag_service
from app.services.scheme_provider import MockSchemeProvider


# Cross-lingual concept buckets (English + Hindi Devanagari + Hinglish)
# Used to deterministically test LlamaIndex's Document, SentenceSplitter, VectorStoreIndex,
# and Retriever pipeline offline without downloading 470MB weights in CI.
MULTILINGUAL_CONCEPT_GROUPS = [
    ["farmer", "kisan", "agriculture", "land", "किसान", "खेती", "कृषि", "निधि", "दस्तावेज़"],
    ["health", "hospital", "ayushman", "insurance", "medical", "स्वास्थ्य", "अस्पताल", "आयुष्मान", "बीमा"],
    ["solar", "rooftop", "electricity", "surya", "bijli", "सोलर", "बिजली", "सूर्य"],
    ["student", "college", "scholarship", "education", "tuition", "छात्र", "छात्रवृत्ति", "कॉलेज", "शिक्षा", "पढ़ाई"],
    ["employment", "wage", "rural", "mgnrega", "labor", "रोजगार", "मनरेगा", "मजदूरी", "ग्रामीण"],
    ["house", "housing", "awas", "pmay", "pucca", "आवास", "घर", "मकान"],
    ["income", "rupees", "lakh", "subsidy", "benefit", "आय", "लाख", "पैसे", "सब्सिडी", "लाभ"],
    ["aadhaar", "document", "certificate", "ration", "bank", "आधार", "दस्तावेज", "प्रमाणपत्र", "बैंक"],
]


class DeterministicMultilingualEmbedding(BaseEmbedding):
    """Deterministic 384-dim multilingual concept embedding for offline LlamaIndex tests."""

    model_name: str = "deterministic-multilingual-test"

    def _embed(self, text: str) -> List[float]:
        vec = [0.0] * 384
        lower = text.lower()
        for idx, terms in enumerate(MULTILINGUAL_CONCEPT_GROUPS):
            score = sum(1.0 for t in terms if t in lower)
            if score > 0:
                vec[idx] = score
        # Add character trigram hashing in remaining dims for fine-grained lexical matching
        for tok in re.findall(r"[\w\u0900-\u097F]+", lower):
            h = hash(tok) % (384 - len(MULTILINGUAL_CONCEPT_GROUPS))
            vec[len(MULTILINGUAL_CONCEPT_GROUPS) + h] += 0.25
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def _get_query_embedding(self, query: str) -> List[float]:
        return self._embed(query)

    async def _aget_query_embedding(self, query: str) -> List[float]:
        return self._embed(query)

    def _get_text_embedding(self, text: str) -> List[float]:
        return self._embed(text)

    async def _aget_text_embedding(self, text: str) -> List[float]:
        return self._embed(text)


def _sample_schemes_with_ids():
    raw = MockSchemeProvider().fetch_all_schemes()
    for idx, s in enumerate(raw, start=1):
        s["id"] = idx
    return raw


def test_build_scheme_document_preserves_metadata_and_fields():
    scheme = _sample_schemes_with_ids()[0]
    doc = rag_service.build_scheme_document(
        scheme,
        rules=scheme["rules"],
        documents=scheme["documents"],
    )

    assert doc.doc_id == "SCH-PM-KISAN-001"
    assert doc.metadata["scheme_id"] == 1
    assert doc.metadata["external_scheme_id"] == "SCH-PM-KISAN-001"
    assert doc.metadata["name"] == "PM Kisan Samman Nidhi"
    assert doc.metadata["category"] == "Agriculture"
    assert doc.metadata["department"] == "Ministry of Agriculture & Farmers Welfare"
    assert doc.metadata["application_url"] == "https://pmkisan.gov.in/RegistrationForm.aspx"
    assert doc.metadata["source_url"] == "https://pmkisan.gov.in"
    assert doc.metadata["status"] == "Active"
    assert "Aadhaar Card" in doc.text
    assert "Mandatory" in doc.text


def test_llamaindex_semantic_retrieval_english_and_hindi():
    embed_model = DeterministicMultilingualEmbedding()
    schemes = _sample_schemes_with_ids()
    docs = [
        rag_service.build_scheme_document(s, rules=s["rules"], documents=s["documents"])
        for s in schemes
    ]

    splitter = SentenceSplitter(chunk_size=512, chunk_overlap=64)
    nodes = splitter.get_nodes_from_documents(docs)
    vector_store = SimpleVectorStore()
    storage_context = StorageContext.from_defaults(vector_store=vector_store)
    index = VectorStoreIndex(nodes, storage_context=storage_context, embed_model=embed_model)
    retriever = index.as_retriever(similarity_top_k=2)

    # 1. English college student scholarship query
    en_student = retriever.retrieve("I am a college student. What scholarships can I apply for?")
    assert any(n.node.metadata["external_scheme_id"] == "SCH-POST-MATRIC-004" for n in en_student)

    # 2. Hindi query against English scheme records (cross-lingual)
    hi_kisan = retriever.retrieve("किसान सम्मान निधि योजना में खेती के लिए कितना लाभ मिलता है?")
    assert any(n.node.metadata["external_scheme_id"] == "SCH-PM-KISAN-001" for n in hi_kisan)

    # 3. Hindi student scholarship query
    hi_student = retriever.retrieve("कॉलेज के छात्रों के लिए छात्रवृत्ति योजना बताएं")
    assert any(n.node.metadata["external_scheme_id"] == "SCH-POST-MATRIC-004" for n in hi_student)

    # 4. Informal Hinglish wording for solar rooftop scheme
    hinglish_solar = retriever.retrieve("solar panel lagwane par bijli subsidy")
    assert any(n.node.metadata["external_scheme_id"] == "SCH-SURYA-GHAR-003" for n in hinglish_solar)


def test_sync_scheme_embeddings_deduplicates_skips_unchanged_and_handles_inactive(monkeypatch):
    schemes = _sample_schemes_with_ids()
    embed_model = DeterministicMultilingualEmbedding()

    # In-memory mock of PGVectorStore + sync table
    deleted_ids = []
    inserted_ref_ids = []
    sync_table = {}

    class FakeVectorStore:
        stores_text = True
        is_embedding_query = True

        def delete(self, ref_doc_id: str, **kwargs):
            deleted_ids.append(ref_doc_id)

        def add(self, nodes, **kwargs):
            for n in nodes:
                inserted_ref_ids.append(n.metadata.get("ref_doc_id"))
            return [n.node_id for n in nodes]

    fake_vs = FakeVectorStore()

    monkeypatch.setattr(rag_service.scheme_dao, "get_all_schemes", lambda status=None: schemes)
    monkeypatch.setattr(
        rag_service.scheme_dao,
        "get_rules_for_schemes",
        lambda ids: {s["id"]: s["rules"] for s in schemes},
    )
    monkeypatch.setattr(
        rag_service.scheme_dao,
        "get_documents_for_schemes",
        lambda ids: {s["id"]: s["documents"] for s in schemes},
    )
    monkeypatch.setattr(rag_service, "_get_existing_sync_map", lambda: dict(sync_table))

    def fake_upsert(sid, ext_id, content_hash, model_id, status, chunk_count):
        sync_table[ext_id] = {
            "scheme_id": sid,
            "external_scheme_id": ext_id,
            "content_hash": content_hash,
            "embedding_model": model_id,
            "status": status,
        }

    monkeypatch.setattr(rag_service, "_upsert_sync_record", fake_upsert)

    # 1. Initial sync indexes all 6 schemes
    stats1 = rag_service.sync_scheme_embeddings(embed_model=embed_model, vector_store=fake_vs)
    assert stats1 == {"indexed": 6, "skipped_unchanged": 0, "deactivated": 0}
    assert len(inserted_ref_ids) == 6

    # 2. Second sync with unchanged schemes skips all 6 (no duplicate embeddings)
    deleted_ids.clear()
    inserted_ref_ids.clear()
    stats2 = rag_service.sync_scheme_embeddings(embed_model=embed_model, vector_store=fake_vs)
    assert stats2 == {"indexed": 0, "skipped_unchanged": 6, "deactivated": 0}
    assert inserted_ref_ids == []

    # 3. Updating a scheme's benefits triggers delete + re-index ONLY for that scheme
    schemes[0]["benefits"] = "₹8,000 / year updated transfer"
    stats3 = rag_service.sync_scheme_embeddings(embed_model=embed_model, vector_store=fake_vs)
    assert stats3 == {"indexed": 1, "skipped_unchanged": 5, "deactivated": 0}
    assert deleted_ids == ["SCH-PM-KISAN-001"]
    assert inserted_ref_ids == ["SCH-PM-KISAN-001"]

    # 4. Marking a scheme Inactive removes its vector embeddings
    deleted_ids.clear()
    schemes[1]["status"] = "Inactive"
    stats4 = rag_service.sync_scheme_embeddings(embed_model=embed_model, vector_store=fake_vs)
    assert stats4 == {"indexed": 0, "skipped_unchanged": 5, "deactivated": 1}
    assert "SCH-AYUSHMAN-002" in deleted_ids


def test_pgvector_store_configuration_and_migration_sql(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example.supabase.co:5432/postgres")
    vs = rag_service.get_pgvector_store()
    assert vs.table_name == "scheme_embeddings"
    assert vs.embed_dim == config.EMBEDDING_DIM

    migration_path = os.path.join(BACKEND_DIR, "migrations", "004_llamaindex_pgvector.sql")
    assert os.path.isfile(migration_path)
    with open(migration_path, "r", encoding="utf-8") as fh:
        sql = fh.read()
    assert "CREATE EXTENSION IF NOT EXISTS vector" in sql
    assert "data_scheme_embeddings" in sql
    assert "vector(384)" in sql
    assert "scheme_embedding_sync" in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql


def test_gemini_rag_answer_grounded_in_retrieved_context_and_missing_info(monkeypatch):
    retrieved_mock = [
        {
            "scheme_id": 1,
            "external_scheme_id": "SCH-PM-KISAN-001",
            "name": "PM Kisan Samman Nidhi",
            "category": "Agriculture",
            "department": "Ministry of Agriculture & Farmers Welfare",
            "benefits": "₹6,000 / year direct transfer",
            "application_url": "https://pmkisan.gov.in/RegistrationForm.aspx",
            "source_url": "https://pmkisan.gov.in",
            "source_name": "PM Kisan Portal",
            "score": 0.91,
            "context_text": (
                "Scheme Name: PM Kisan Samman Nidhi\n"
                "Benefits: ₹6,000 / year direct transfer\n"
                "Official Application URL: https://pmkisan.gov.in/RegistrationForm.aspx"
            ),
        }
    ]

    monkeypatch.setattr(rag_service, "retrieve_relevant_schemes", lambda q, top_k=None: retrieved_mock)

    fake_provider = ai_service.GeminiAIProvider(api_key="fake-key", model_name="gemini-3.5-flash-lite")
    mock_models = MagicMock()
    mock_models.generate_content.return_value = SimpleNamespace(
        text="You can apply for PM Kisan Samman Nidhi at https://pmkisan.gov.in/RegistrationForm.aspx for ₹6,000 / year."
    )
    monkeypatch.setattr(fake_provider, "_get_client", lambda: SimpleNamespace(models=mock_models))
    monkeypatch.setattr(ai_service, "get_ai_provider", lambda: fake_provider)

    res = ai_service.generate_assistant_reply(
        message="How can I apply for PM-KISAN?",
        language="en",
    )
    assert res["provider"] == "gemini"
    assert res["retrieval_source"] == "llamaindex_pgvector"
    assert res["matched_schemes"][0]["application_url"] == "https://pmkisan.gov.in/RegistrationForm.aspx"

    # Verify retrieved context was actually passed to Gemini
    sent_contents = mock_models.generate_content.call_args.kwargs["contents"]
    assert "PM Kisan Samman Nidhi" in sent_contents[-1].parts[0].text
    assert "https://pmkisan.gov.in/RegistrationForm.aspx" in sent_contents[-1].parts[0].text

    # Test insufficient / missing retrieved information case
    monkeypatch.setattr(rag_service, "retrieve_relevant_schemes", lambda q, top_k=None: [])
    mock_models.generate_content.return_value = SimpleNamespace(
        text="I could not find reliable details for this scheme in Yoj-Setu's verified database. Please check https://myscheme.gov.in."
    )
    res_missing = ai_service.generate_assistant_reply(
        message="Tell me about XYZ Imaginary Scheme 2099",
        language="en",
    )
    sent_missing = mock_models.generate_content.call_args.kwargs["contents"]
    assert "No matching active schemes were found" in sent_missing[-1].parts[0].text
    assert res_missing["matched_schemes"] == []
