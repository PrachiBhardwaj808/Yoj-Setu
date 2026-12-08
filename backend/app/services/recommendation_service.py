# app/services/recommendation_service.py
#
# Ranks deterministically evaluated schemes and generates grounded recommendations.
# Never alters deterministic eligibility status, and always computes aggregate counts
# from the full evaluated dataset before filtering/pagination.

from typing import Optional, List
from app.dao import scheme_dao
from app.services.profile_normalizer import normalize_profile
from app.services.eligibility_engine import evaluate_eligibility

STATUS_RANK_ORDER = {
    "ELIGIBLE": 1,
    "INSUFFICIENT_INFORMATION": 2,
    "NOT_ELIGIBLE": 3,
}


def _generate_grounded_reason(eval_result: dict, profile: dict) -> str:
    """
    Generates a natural language explanation grounded strictly in verified evaluation results.
    Never invents requirements and never falsely claims documents are ready when missing/unknown.
    """
    status = eval_result["status"]
    scheme_name = eval_result["scheme_name"]
    passed = eval_result["passed_conditions"]
    failed = eval_result.get("failed_mandatory_conditions") or [
        f for f in eval_result.get("failed_conditions", []) if f.get("is_mandatory", True)
    ]
    missing = eval_result["missing_information"]
    doc_status = eval_result.get("document_readiness_status", "READY")
    missing_docs = eval_result.get("missing_documents", [])
    unknown_docs = eval_result.get("unknown_documents", [])

    if status == "ELIGIBLE":
        passed_fields = [p["field"].replace("_", " ") for p in passed]
        optional_failures = eval_result.get("failed_optional_conditions", [])
        doc_note = ""
        if doc_status == "READY" and eval_result.get("documents"):
            doc_note = " and have required documentation"
        elif missing_docs:
            doc_note = f" (missing documents: {', '.join(missing_docs)})"
        elif unknown_docs:
            doc_note = f" (confirm documents: {', '.join(unknown_docs)})"

        if optional_failures:
            opt_names = ", ".join([f["field"].replace("_", " ") for f in optional_failures])
            return f"You meet all mandatory eligibility criteria for {scheme_name} (optional preference not met: {opt_names}){doc_note}."
        if passed_fields:
            reasons = ", ".join(passed_fields[:3])
            return f"You meet key criteria for {scheme_name} ({reasons}){doc_note}."
        return f"Your profile matches all eligibility criteria for {scheme_name}{doc_note}."

    if status == "INSUFFICIENT_INFORMATION":
        missing_fields = ", ".join([m.replace("_", " ") for m in missing])
        return f"Cannot confirm eligibility for {scheme_name}; missing details for: {missing_fields}."

    failed_reasons = [f.get("reason") or f.get("description", "") for f in failed]
    if not failed_reasons:
        failed_reasons = [f.get("reason") or f.get("description", "") for f in eval_result.get("failed_conditions", [])]
    reason_str = "; ".join([r for r in failed_reasons[:2] if r])
    return f"Currently not eligible for {scheme_name}: {reason_str}."


def _sort_evaluated_results(
    results: list[dict],
    sort_by: str = "priority",
    sort_order: str = "ASC",
) -> list[dict]:
    sort_key = (sort_by or "priority").strip().lower()
    reverse = (sort_order or "ASC").strip().upper() == "DESC"

    if sort_key == "match_score":
        return sorted(
            results,
            key=lambda x: (
                x["match_score"],
                x["document_readiness_score"],
                -STATUS_RANK_ORDER.get(x["status"], 9),
                -int(x.get("scheme_id") or 0),
            ),
            reverse=not reverse,
        )
    if sort_key in ("name", "scheme_name"):
        return sorted(
            results,
            key=lambda x: ((x.get("scheme_name") or "").lower(), int(x.get("scheme_id") or 0)),
            reverse=reverse,
        )
    if sort_key == "document_readiness_score":
        return sorted(
            results,
            key=lambda x: (x["document_readiness_score"], x["match_score"], -(x.get("scheme_id") or 0)),
            reverse=not reverse,
        )

    ordered = sorted(
        results,
        key=lambda x: (
            STATUS_RANK_ORDER.get(x["status"], 9),
            -x["match_score"],
            -x["document_readiness_score"],
            int(x.get("scheme_id") or 0),
        ),
    )
    if reverse:
        ordered.reverse()
    return ordered


def generate_recommendations(
    user_profile: dict,
    user_documents: Optional[List[str]] = None,
    category_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    sort_by: str = "priority",
    sort_order: str = "ASC",
    limit: Optional[int] = 20,
    offset: int = 0,
) -> dict:
    """
    1. Normalizes user profile without inventing missing defaults.
    2. Fetches all active schemes from DB (pre-filtered by category if provided).
    3. Evaluates eligibility deterministically for every scheme.
    4. Computes aggregate totals from the FULL evaluated dataset before filtering/pagination.
    5. Sorts, assigns priority rank, and slices [offset : offset + limit].
    """
    normalized_profile = normalize_profile(user_profile)
    user_docs = user_documents or []

    all_schemes = scheme_dao.get_all_schemes(category=category_filter)
    scheme_ids = [s["id"] for s in all_schemes]
    rules_by_scheme = scheme_dao.get_rules_for_schemes(scheme_ids)
    docs_by_scheme = scheme_dao.get_documents_for_schemes(scheme_ids)

    evaluated_results = []
    eligible_count = 0
    insufficient_information_count = 0
    not_eligible_count = 0
    high_confidence_count = 0

    for scheme in all_schemes:
        scheme_id = scheme["id"]
        rules = rules_by_scheme.get(scheme_id, [])
        documents = docs_by_scheme.get(scheme_id, [])

        eval_result = evaluate_eligibility(scheme, rules, documents, normalized_profile, user_docs)

        eval_result["source_name"] = scheme.get("source_name")
        eval_result["source_url"] = scheme.get("source_url", "")
        eval_result["application_url"] = scheme.get("application_url", "")
        eval_result["department"] = scheme.get("department", "")
        eval_result["government_level"] = scheme.get("government_level", "Central")
        eval_result["state"] = scheme.get("state", "All India")
        eval_result["last_updated"] = str(scheme.get("last_updated", ""))
        eval_result["verification_status"] = scheme.get("verification_status", "unverified")
        eval_result["is_demo_data"] = bool(scheme.get("is_demo_data", True))
        eval_result["last_checked_date"] = scheme.get("last_checked_date")
        eval_result["rule_version"] = scheme.get("rule_version", "1.0-demo")
        eval_result["trust_note"] = scheme.get("trust_note")

        eval_result["name"] = eval_result.get("scheme_name", "")
        eval_result["title"] = eval_result.get("scheme_name", "")
        eval_result["benefits"] = eval_result.get("benefit", "")
        eval_result["benefitAmount"] = eval_result.get("benefit", "")

        eval_result["reason"] = _generate_grounded_reason(eval_result, normalized_profile)

        if eval_result["status"] == "ELIGIBLE":
            eligible_count += 1
            if eval_result["match_score"] >= 85:
                high_confidence_count += 1
        elif eval_result["status"] == "INSUFFICIENT_INFORMATION":
            insufficient_information_count += 1
        else:
            not_eligible_count += 1

        evaluated_results.append(eval_result)

    total_evaluated = len(evaluated_results)
    more_to_explore_count = max(0, total_evaluated - eligible_count)

    sorted_results = _sort_evaluated_results(evaluated_results, sort_by=sort_by, sort_order=sort_order)
    for idx, item in enumerate(sorted_results, start=1):
        item["priority"] = idx

    if status_filter and status_filter.strip().lower() != "all":
        target_status = status_filter.strip().upper()
        sorted_results = [r for r in sorted_results if r["status"] == target_status]

    safe_offset = max(0, int(offset or 0))
    if limit is not None and limit > 0:
        paginated_results = sorted_results[safe_offset:safe_offset + int(limit)]
    else:
        paginated_results = sorted_results[safe_offset:]

    return {
        "total_evaluated": total_evaluated,
        "eligible_count": eligible_count,
        "insufficient_information_count": insufficient_information_count,
        "not_eligible_count": not_eligible_count,
        "high_confidence_count": high_confidence_count,
        "more_to_explore_count": more_to_explore_count,
        "returned_count": len(paginated_results),
        "limit": limit,
        "offset": safe_offset,
        "recommendations": paginated_results,
    }


class RecommendationService:
    """Class wrapper for dependency injection or OOP invocation."""
    def generate_recommendations(
        self,
        user_profile: dict,
        user_documents: Optional[List[str]] = None,
        category_filter: Optional[str] = None,
        status_filter: Optional[str] = None,
        sort_by: str = "priority",
        sort_order: str = "ASC",
        limit: Optional[int] = 20,
        offset: int = 0,
    ) -> dict:
        return generate_recommendations(
            user_profile=user_profile,
            user_documents=user_documents,
            category_filter=category_filter,
            status_filter=status_filter,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
