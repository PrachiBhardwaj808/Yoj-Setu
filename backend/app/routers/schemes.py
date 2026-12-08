# app/routers/schemes.py
#
# Production Router for Government Scheme Discovery, Ingestion, Eligibility, and Recommendations.

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel

from app.dao import scheme_dao, scheme_sync_dao
from app.services import auth_service, rag_service
from app.services.profile_normalizer import normalize_profile
from app.services.scheme_ingestion_service import SchemeIngestionService, sync_schemes
from app.services.eligibility_engine import EligibilityEngine
from app.services.recommendation_service import RecommendationService
from app.schemas.scheme_schemas import SchemeResponse, RecommendationResponse, SchemeDetailResponse

router = APIRouter(prefix="/schemes", tags=["Government Schemes"])


class EvaluateEligibilityRequest(BaseModel):
    user_profile: dict
    user_documents: Optional[List[str]] = None


class RecommendationRequest(BaseModel):
    user_profile: dict
    user_documents: Optional[List[str]] = None
    category: Optional[str] = None
    limit: Optional[int] = 20


@router.get("", response_model=List[SchemeResponse])
def get_all_schemes(
    category: Optional[str] = Query(None, description="Filter by category"),
    state: Optional[str] = Query(None, description="Filter by state"),
    search: Optional[str] = Query(None, description="Search keyword in scheme name, category, benefits, or description"),
    status_filter: Optional[str] = Query("Active", description="Filter by status"),
    sort_by: str = Query("id", description="Sort column (id, name, category, state, last_updated, created_at)"),
    sort_order: str = Query("ASC", description="Sort direction (ASC or DESC)"),
    limit: Optional[int] = Query(None, ge=1, le=200, description="Pagination page size"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
):
    """
    Fetch government schemes from PostgreSQL with filtering, search, sorting, and pagination.
    """
    try:
        return scheme_dao.get_all_schemes(
            category=category if isinstance(category, str) else None,
            state=state if isinstance(state, str) else None,
            status=status_filter if isinstance(status_filter, str) else "Active",
            search=search if isinstance(search, str) else None,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch schemes: {str(e)}")


@router.get("/stats")
def get_scheme_stats():
    """Returns aggregated counts of schemes across categories."""
    try:
        return scheme_dao.get_scheme_stats()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to compute scheme statistics: {str(e)}")


@router.get("/sync/status")
def get_sync_status(admin_user: dict = Depends(auth_service.require_admin)):
    """Administrator-only endpoint returning synchronization history and embedding index status."""
    try:
        return scheme_sync_dao.get_sync_status_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch sync status: {str(e)}")


@router.post("/sync")
def trigger_admin_scheme_sync(
    mark_missing_inactive: bool = Query(False, description="Mark absent schemes from same source as Inactive"),
    admin_user: dict = Depends(auth_service.require_admin),
):
    """Administrator-only manual synchronization from configured scheme provider (myScheme or mock)."""
    try:
        return sync_schemes(
            triggered_by=f"admin:{admin_user['id']}",
            mark_missing_inactive=mark_missing_inactive,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scheme synchronization failed: {str(e)}")


@router.post("/sync/retry-indexing")
def retry_embedding_indexing(admin_user: dict = Depends(auth_service.require_admin)):
    """Administrator-only endpoint to retry LlamaIndex pgvector indexing for unindexed/changed schemes."""
    try:
        stats = rag_service.sync_scheme_embeddings()
        return {"status": "success", "stats": stats}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Embedding indexing failed: {str(e)}")


@router.get("/{scheme_id}", response_model=SchemeDetailResponse)
def get_scheme_by_id(scheme_id: int):
    """
    Get detailed scheme profile by ID, including eligibility rules and document requirements.
    """
    scheme = scheme_dao.get_scheme_by_id(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail=f"Scheme with ID {scheme_id} not found.")

    scheme["rules"] = scheme_dao.get_rules_for_scheme(scheme_id)
    scheme["documents"] = scheme_dao.get_documents_for_scheme(scheme_id)
    return scheme


@router.post("/ingest")
def trigger_scheme_ingestion(current_user: dict = Depends(auth_service.get_current_user)):
    """
    Trigger scheme ingestion service to fetch schemes from configured provider
    and atomically upsert them into PostgreSQL.
    Requires an authenticated user.
    """
    try:
        service = SchemeIngestionService()
        result = service.ingest_schemes()
        return {
            "status": "success",
            "message": "Scheme ingestion completed successfully.",
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scheme ingestion failed: {str(e)}")


@router.post("/{scheme_id}/check-eligibility")
def check_single_scheme_eligibility(scheme_id: int, req: EvaluateEligibilityRequest):
    """
    Deterministically check eligibility of a single user profile against a specific scheme.
    Normalizes profile inputs to guarantee consistent numeric and categorical evaluation.
    """
    if not req.user_profile or not isinstance(req.user_profile, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid request: user_profile must be a valid, non-empty dictionary.",
        )

    scheme = scheme_dao.get_scheme_by_id(scheme_id)
    if not scheme:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scheme with ID {scheme_id} not found.",
        )

    scheme["rules"] = scheme_dao.get_rules_for_scheme(scheme_id)
    scheme["documents"] = scheme_dao.get_documents_for_scheme(scheme_id)

    normalized_profile = normalize_profile(req.user_profile)
    engine = EligibilityEngine()
    result = engine.evaluate_scheme(scheme, normalized_profile, req.user_documents or [])
    return result.to_dict()


@router.post("/recommend", response_model=RecommendationResponse)
def get_scheme_recommendations(req: RecommendationRequest):
    """
    Core Recommendation Endpoint:
    1. Pre-filters schemes based on category.
    2. Runs deterministic eligibility engine using batch-fetched rules/documents.
    3. Ranks schemes and generates grounded explanations without altering eligibility.
    """
    try:
        recommendation_service = RecommendationService()
        return recommendation_service.generate_recommendations(
            user_profile=req.user_profile,
            user_documents=req.user_documents or [],
            category_filter=req.category,
            limit=req.limit or 20,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate scheme recommendations: {str(e)}")
