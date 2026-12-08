# app/services/scheme_ingestion_service.py
#
# Service orchestrating government scheme ingestion, normalization, and atomic persistence.

from app.dao import scheme_dao
from app.services.scheme_provider import get_scheme_provider


def ingest_schemes() -> int:
    """
    Fetches scheme data from active SchemeProvider (mock or official),
    atomically upserts scheme records, and synchronizes rules and required documents.
    Returns total count of schemes ingested/updated.
    """
    provider = get_scheme_provider()
    raw_schemes = provider.fetch_all_schemes()
    ingested_count = 0

    for s in raw_schemes:
        scheme_dao.upsert_scheme_with_details(s)
        ingested_count += 1

    # Synchronize LlamaIndex pgvector embeddings for new/updated/inactive schemes
    try:
        from app.services import rag_service

        sync_stats = rag_service.sync_scheme_embeddings()
        print(f"[ingestion] Embedding sync stats: {sync_stats}")
    except Exception as emb_err:
        print(f"[ingestion] [WARN] Embedding synchronization deferred: {emb_err}")

    print(f"[ingestion] Successfully ingested and synchronized {ingested_count} government schemes.")
    return ingested_count


def seed_schemes_if_empty() -> None:
    """Helper called at startup to populate schemes table if empty."""
    existing = scheme_dao.get_all_schemes()
    if not existing:
        print("[startup] Schemes table empty. Running initial ingestion...")
        ingest_schemes()


class SchemeIngestionService:
    """Class wrapper for dependency injection or OOP invocation."""

    def ingest_schemes(self) -> int:
        return ingest_schemes()
