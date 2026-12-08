# app/services/rag_service.py
#
# Retrieval-Augmented Generation (RAG) service built with the open-source LlamaIndex framework.
# - Document conversion & chunking: llama_index.core.Document + SentenceSplitter
# - Embeddings: HuggingFaceEmbedding (paraphrase-multilingual-MiniLM-L12-v2) with
#               Gemini multilingual BaseEmbedding fallback when local _rust tokenizers are blocked
# - Vector storage & retrieval: llama_index.vector_stores.postgres.PGVectorStore (Supabase pgvector)

import hashlib
import logging
import sys
import types
from typing import Any, Dict, List, Optional

from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.vector_stores.types import (
    FilterOperator,
    MetadataFilter,
    MetadataFilters,
)

from app import config
from app.dao import scheme_dao
from app.db import build_postgres_dsn, get_connection

logger = logging.getLogger(__name__)

PGVECTOR_TABLE_NAME = "scheme_embeddings"
_cached_embed_model: Optional[BaseEmbedding] = None


def _import_pgvector_store():
    """
    Imports LlamaIndex PGVectorStore.
    If Windows Application Control blocks asyncpg's compiled protocol binary,
    registers a lightweight placeholder module so synchronous psycopg2 PGVectorStore works cleanly.
    """
    try:
        import asyncpg  # noqa: F401
    except ImportError:
        if "asyncpg" not in sys.modules:
            sys.modules["asyncpg"] = types.ModuleType("asyncpg")
    from llama_index.vector_stores.postgres import PGVectorStore

    return PGVectorStore


class GeminiMultilingualEmbedding(BaseEmbedding):
    """
    LlamaIndex BaseEmbedding adapter using Google Gemini's multilingual embedding model
    (output_dimensionality=384 to match pgvector schema).
    """

    model_name: str = "gemini-embedding-001"
    api_key: str = ""
    embed_dim: int = 384

    def _embed_text(self, text: str) -> List[float]:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        res = client.models.embed_content(
            model=self.model_name,
            contents=text,
            config=types.EmbedContentConfig(output_dimensionality=self.embed_dim),
        )
        return list(res.embeddings[0].values)

    def _get_query_embedding(self, query: str) -> List[float]:
        return self._embed_text(query)

    async def _aget_query_embedding(self, query: str) -> List[float]:
        return self._embed_text(query)

    def _get_text_embedding(self, text: str) -> List[float]:
        return self._embed_text(text)

    async def _aget_text_embedding(self, text: str) -> List[float]:
        return self._embed_text(text)


def get_embedding_model() -> BaseEmbedding:
    """
    Returns the configured LlamaIndex embedding model.
    Primary: Open-source HuggingFace Sentence Transformers (`paraphrase-multilingual-MiniLM-L12-v2`, 384-dim)
    for cross-lingual Hindi & English semantic retrieval.
    Fallback: GeminiMultilingualEmbedding if `EMBEDDING_PROVIDER=gemini` or if OS policy blocks local `_rust` tokenizers.
    """
    global _cached_embed_model
    if _cached_embed_model is not None:
        return _cached_embed_model

    provider = (config.EMBEDDING_PROVIDER or "huggingface").strip().lower()
    if provider == "huggingface":
        try:
            from llama_index.embeddings.huggingface import HuggingFaceEmbedding

            _cached_embed_model = HuggingFaceEmbedding(model_name=config.EMBEDDING_MODEL)
            return _cached_embed_model
        except ImportError as exc:
            logger.warning(
                "HuggingFaceEmbedding could not be loaded (%s). Checking Gemini embedding fallback.",
                exc,
            )

    api_key = (config.GEMINI_API_KEY or "").strip()
    if api_key and api_key not in ("YOUR_GEMINI_API_KEY", "CHANGE_ME"):
        _cached_embed_model = GeminiMultilingualEmbedding(
            api_key=api_key,
            embed_dim=config.EMBEDDING_DIM,
        )
        return _cached_embed_model

    raise RuntimeError(
        "No usable embedding model is available in this environment "
        "(HuggingFace tokenizers blocked/unavailable and GEMINI_API_KEY not configured)."
    )


def get_pgvector_store():
    """
    Creates a LlamaIndex PGVectorStore connected to Supabase PostgreSQL via DATABASE_URL (psycopg2).
    Uses perform_setup=False so schema changes are controlled explicitly via SQL migrations.
    """
    PGVectorStore = _import_pgvector_store()
    dsn = build_postgres_dsn()
    if dsn.startswith("postgresql://"):
        sa_url = "postgresql+psycopg2://" + dsn[len("postgresql://") :]
    else:
        sa_url = dsn

    return PGVectorStore.from_params(
        connection_string=sa_url,
        table_name=PGVECTOR_TABLE_NAME,
        schema_name="public",
        embed_dim=config.EMBEDDING_DIM,
        use_jsonb=True,
        perform_setup=False,
    )


def _format_rules_text(rules: List[dict]) -> str:
    if not rules:
        return "No specific eligibility rules listed in database."
    lines = []
    for r in rules:
        req_label = "Mandatory" if r.get("is_mandatory", True) else "Optional"
        cond = (r.get("raw_condition_text") or "").strip()
        if not cond:
            cond = f"{r.get('field_name', '')} {r.get('operator', '')} {r.get('field_value', '')}".strip()
        lines.append(f"- [{req_label}] {cond}")
    return "\n".join(lines)


def _format_documents_text(documents: List[dict]) -> str:
    if not documents:
        return "No specific documents listed in database."
    lines = []
    for d in documents:
        req_label = "Mandatory" if d.get("is_mandatory", True) else "Optional"
        desc = (d.get("description") or "").strip()
        suffix = f": {desc}" if desc else ""
        lines.append(f"- [{req_label}] {d.get('document_name', '')}{suffix}")
    return "\n".join(lines)


def build_scheme_document(
    scheme: Dict[str, Any],
    rules: Optional[List[dict]] = None,
    documents: Optional[List[dict]] = None,
) -> Document:
    """
    Converts a PostgreSQL scheme record (plus its rules and documents) into a LlamaIndex Document
    with structured metadata preserved on every chunk.
    """
    rules = rules or []
    documents = documents or []

    ext_id = str(scheme.get("external_scheme_id") or scheme.get("id"))
    rules_text = _format_rules_text(rules)
    docs_text = _format_documents_text(documents)

    content = "\n".join(
        [
            f"Scheme Name: {scheme.get('name', '')}",
            f"External Scheme ID: {ext_id}",
            f"Category: {scheme.get('category', '')}",
            f"Government Level: {scheme.get('government_level', 'Central')}",
            f"State: {scheme.get('state', 'All India')}",
            f"Department: {scheme.get('department', '')}",
            f"Benefits: {scheme.get('benefits', '')}",
            f"Description: {scheme.get('description', '')}",
            f"Eligibility Rules:\n{rules_text}",
            f"Required Documents:\n{docs_text}",
            f"Application Method: {scheme.get('application_method', 'Online')}",
            f"Official Application URL: {scheme.get('application_url', '')}",
            f"Official Source: {scheme.get('source_name', 'MyScheme Portal')} ({scheme.get('source_url', '')})",
        ]
    )

    metadata = {
        "scheme_id": int(scheme["id"]) if scheme.get("id") is not None else None,
        "external_scheme_id": ext_id,
        "ref_doc_id": ext_id,
        "name": str(scheme.get("name") or ""),
        "category": str(scheme.get("category") or ""),
        "department": str(scheme.get("department") or ""),
        "government_level": str(scheme.get("government_level") or "Central"),
        "state": str(scheme.get("state") or "All India"),
        "benefits": str(scheme.get("benefits") or ""),
        "application_method": str(scheme.get("application_method") or "Online"),
        "application_url": str(scheme.get("application_url") or ""),
        "source_url": str(scheme.get("source_url") or ""),
        "source_name": str(scheme.get("source_name") or "MyScheme Portal"),
        "status": str(scheme.get("status") or "Active"),
    }

    doc = Document(
        text=content,
        metadata=metadata,
        doc_id=ext_id,
        excluded_embed_metadata_keys=["scheme_id", "ref_doc_id", "application_url", "source_url", "status"],
        excluded_llm_metadata_keys=["ref_doc_id"],
    )
    return doc


def compute_scheme_content_hash(doc: Document) -> str:
    """Computes a deterministic SHA-256 hash over document text and key metadata."""
    payload = f"{doc.text}|{doc.metadata.get('status', '')}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _get_existing_sync_map() -> Dict[str, dict]:
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT scheme_id, external_scheme_id, content_hash, embedding_model, status FROM scheme_embedding_sync"
        )
        return {row["external_scheme_id"]: row for row in cur.fetchall()}


def _upsert_sync_record(
    scheme_id: int,
    external_scheme_id: str,
    content_hash: str,
    embedding_model: str,
    status: str,
    chunk_count: int,
) -> None:
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            INSERT INTO scheme_embedding_sync (
                scheme_id, external_scheme_id, content_hash, embedding_model, status, chunk_count, last_synced_at
            ) VALUES (%s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (scheme_id) DO UPDATE SET
                external_scheme_id = EXCLUDED.external_scheme_id,
                content_hash = EXCLUDED.content_hash,
                embedding_model = EXCLUDED.embedding_model,
                status = EXCLUDED.status,
                chunk_count = EXCLUDED.chunk_count,
                last_synced_at = NOW()
            """,
            (scheme_id, external_scheme_id, content_hash, embedding_model, status, chunk_count),
        )
        conn.commit()


def sync_scheme_embeddings(
    scheme_ids: Optional[List[int]] = None,
    embed_model: Optional[BaseEmbedding] = None,
    vector_store: Optional[Any] = None,
) -> Dict[str, int]:
    """
    Synchronizes PostgreSQL scheme records with LlamaIndex PGVectorStore:
    - Skips unchanged active schemes (no duplicate or unnecessary embedding regeneration)
    - Deletes prior vectors before re-inserting updated schemes
    - Removes inactive schemes from vector retrieval
    """
    all_schemes = scheme_dao.get_all_schemes(status=None)
    if scheme_ids is not None:
        id_set = set(scheme_ids)
        all_schemes = [s for s in all_schemes if s["id"] in id_set]

    if not all_schemes:
        return {"indexed": 0, "skipped_unchanged": 0, "deactivated": 0}

    target_ids = [s["id"] for s in all_schemes]
    rules_map = scheme_dao.get_rules_for_schemes(target_ids)
    docs_map = scheme_dao.get_documents_for_schemes(target_ids)

    embed_model = embed_model or get_embedding_model()
    vector_store = vector_store or get_pgvector_store()
    sync_map = _get_existing_sync_map()
    model_id = getattr(embed_model, "model_name", str(type(embed_model).__name__))

    splitter = SentenceSplitter(chunk_size=512, chunk_overlap=64)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    stats = {"indexed": 0, "skipped_unchanged": 0, "deactivated": 0}

    for s in all_schemes:
        sid = s["id"]
        ext_id = str(s["external_scheme_id"])
        status = str(s.get("status") or "Active")
        existing_sync = sync_map.get(ext_id)

        if status.lower() != "active":
            vector_store.delete(ref_doc_id=ext_id)
            _upsert_sync_record(sid, ext_id, "INACTIVE", model_id, status, 0)
            stats["deactivated"] += 1
            continue

        doc = build_scheme_document(s, rules=rules_map.get(sid, []), documents=docs_map.get(sid, []))
        content_hash = compute_scheme_content_hash(doc)

        if (
            existing_sync
            and existing_sync.get("content_hash") == content_hash
            and existing_sync.get("embedding_model") == model_id
            and str(existing_sync.get("status", "")).lower() == "active"
        ):
            stats["skipped_unchanged"] += 1
            continue

        # Prevent duplicate embeddings by removing previous chunks for this stable scheme ID
        vector_store.delete(ref_doc_id=ext_id)

        nodes = splitter.get_nodes_from_documents([doc])
        for node in nodes:
            node.metadata["ref_doc_id"] = ext_id

        VectorStoreIndex(
            nodes,
            storage_context=storage_context,
            embed_model=embed_model,
            show_progress=False,
        )
        _upsert_sync_record(sid, ext_id, content_hash, model_id, status, len(nodes))
        stats["indexed"] += 1

    return stats


def retrieve_relevant_schemes(
    query: str,
    top_k: Optional[int] = None,
    embed_model: Optional[BaseEmbedding] = None,
    vector_store: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """
    Uses LlamaIndex VectorStoreIndex + PGVectorStore to retrieve the most semantically relevant
    active schemes for a user query (in Hindi, English, or mixed phrasing).
    Deduplicates multiple chunks per scheme and filters below score threshold.
    """
    k = top_k or config.RAG_TOP_K
    embed_model = embed_model or get_embedding_model()
    vector_store = vector_store or get_pgvector_store()

    index = VectorStoreIndex.from_vector_store(
        vector_store=vector_store,
        embed_model=embed_model,
    )
    filters = MetadataFilters(
        filters=[MetadataFilter(key="status", value="Active", operator=FilterOperator.EQ)]
    )
    retriever = index.as_retriever(similarity_top_k=max(k * 2, 6), filters=filters)
    nodes_with_scores = retriever.retrieve(query)

    by_scheme: Dict[str, Dict[str, Any]] = {}
    for item in nodes_with_scores:
        score = float(item.score) if item.score is not None else 1.0
        if score < config.RAG_SCORE_THRESHOLD:
            continue

        meta = item.node.metadata or {}
        ext_id = str(meta.get("external_scheme_id") or meta.get("ref_doc_id") or "")
        if not ext_id:
            continue

        prev = by_scheme.get(ext_id)
        if prev is None or score > prev["score"]:
            by_scheme[ext_id] = {
                "scheme_id": meta.get("scheme_id"),
                "external_scheme_id": ext_id,
                "name": meta.get("name", ""),
                "category": meta.get("category", ""),
                "department": meta.get("department", ""),
                "benefits": meta.get("benefits", ""),
                "application_url": meta.get("application_url", ""),
                "source_url": meta.get("source_url", ""),
                "source_name": meta.get("source_name", "MyScheme Portal"),
                "score": round(score, 4),
                "context_text": item.node.get_content(),
            }

    ranked = sorted(by_scheme.values(), key=lambda x: x["score"], reverse=True)
    return ranked[:k]
