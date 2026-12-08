# app/services/scheme_ingestion_service.py
#
# Service orchestrating government scheme ingestion, synchronization, audit logging,
# and incremental LlamaIndex vector index updates.

import logging
from typing import Any, Dict, Optional

from app import config
from app.dao import scheme_dao, scheme_sync_dao
from app.services.scheme_provider import get_scheme_provider

logger = logging.getLogger(__name__)


def sync_schemes(
    triggered_by: str = "manual",
    mark_missing_inactive: bool = False,
) -> Dict[str, Any]:
    """
    Fetches schemes from active SchemeProvider (official myScheme or mock),
    upserts records without duplicating external_scheme_id, optionally marks missing
    schemes from the same source as Inactive, logs audit counts, and triggers
    incremental LlamaIndex embedding synchronization.
    """
    provider_name = (config.SCHEME_PROVIDER or "mock").strip().lower()
    log_id: Optional[int] = None
    try:
        log_id = scheme_sync_dao.create_sync_log(provider=provider_name, triggered_by=triggered_by)
    except Exception as log_err:
        logger.debug("Sync log table unavailable yet (%s); continuing without DB audit row.", log_err)

    try:
        provider = get_scheme_provider()
        raw_schemes = provider.fetch_all_schemes()
        if not isinstance(raw_schemes, list):
            raise ValueError("Scheme provider returned an invalid payload (expected list).")

        existing_map = {
            s["external_scheme_id"]: s
            for s in scheme_dao.get_all_schemes(status=None)
        }

        inserted_count = 0
        updated_count = 0
        deactivated_count = 0
        changed_ids = []
        seen_ext_ids = set()

        for s in raw_schemes:
            ext_id = s.get("external_scheme_id")
            if not ext_id:
                continue
            seen_ext_ids.add(ext_id)
            existed = ext_id in existing_map
            sid = scheme_dao.upsert_scheme_with_details(s)
            changed_ids.append(sid)
            if existed:
                updated_count += 1
            else:
                inserted_count += 1

        # Safe inactive detection: only when explicitly requested and provider returned records
        if mark_missing_inactive and seen_ext_ids:
            source_label = "myScheme Official API" if provider_name == "official" else "MyScheme Portal"
            for ext_id, existing_row in existing_map.items():
                if (
                    ext_id not in seen_ext_ids
                    and existing_row.get("source_name") == source_label
                    and str(existing_row.get("status", "")).lower() == "active"
                ):
                    scheme_dao.update_scheme(
                        scheme_id=existing_row["id"],
                        name=existing_row["name"],
                        description=existing_row.get("description") or "",
                        benefits=existing_row.get("benefits") or "",
                        category=existing_row.get("category") or "General",
                        government_level=existing_row.get("government_level") or "Central",
                        state=existing_row.get("state") or "All India",
                        department=existing_row.get("department") or "Government Department",
                        source_url=existing_row.get("source_url") or "https://myscheme.gov.in",
                        source_name=existing_row.get("source_name") or "MyScheme Portal",
                        application_url=existing_row.get("application_url") or "https://myscheme.gov.in",
                        application_method=existing_row.get("application_method") or "Online",
                        status="Inactive",
                    )
                    changed_ids.append(existing_row["id"])
                    deactivated_count += 1

        indexed_count = 0
        try:
            from app.services import rag_service

            sync_stats = rag_service.sync_scheme_embeddings(scheme_ids=changed_ids or None)
            indexed_count = int(sync_stats.get("indexed", 0))
            logger.info("[ingestion] Embedding sync stats: %s", sync_stats)
        except Exception as emb_err:
            logger.warning("[ingestion] Embedding synchronization deferred: %s", emb_err)

        if log_id is not None:
            scheme_sync_dao.complete_sync_log(
                log_id=log_id,
                status="success",
                inserted_count=inserted_count,
                updated_count=updated_count,
                deactivated_count=deactivated_count,
                indexed_count=indexed_count,
            )

        return {
            "status": "success",
            "provider": provider_name,
            "total": inserted_count + updated_count,
            "inserted": inserted_count,
            "updated": updated_count,
            "deactivated": deactivated_count,
            "indexed": indexed_count,
        }
    except Exception as exc:
        if log_id is not None:
            try:
                scheme_sync_dao.complete_sync_log(
                    log_id=log_id,
                    status="failed",
                    error_message=str(exc)[:1000],
                )
            except Exception:
                pass
        raise


def ingest_schemes() -> int:
    """
    Backward-compatible ingestion entry point returning total count of schemes ingested/updated.
    """
    result = sync_schemes(triggered_by="ingest_endpoint", mark_missing_inactive=False)
    print(f"[ingestion] Successfully ingested and synchronized {result['total']} government schemes.")
    return int(result["total"])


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
