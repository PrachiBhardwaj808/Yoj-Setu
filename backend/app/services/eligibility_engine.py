# app/services/eligibility_engine.py
#
# Deterministic Eligibility Evaluation Engine — NEVER asks LLM to calculate eligibility.
# Evaluates normalized profile values against structured rules using pure Python logic.
# Preserves tri-state outcomes (PASS, FAIL, UNKNOWN) and never lets missing data
# silently count as a pass or fail.

import re
from typing import Any, Optional, List, Tuple
from app.services.profile_normalizer import (
    UNINFORMATIVE_STRINGS,
    parse_doc_availability,
    parse_income_interval,
    parse_income_range,
)


def _is_doc_truthy(val: Any) -> bool:
    """Boolean helper preserved for callers; tri-state code uses parse_doc_availability."""
    return parse_doc_availability(val) is True


DOCUMENT_FIELD_MAPPING = {
    "aadhaar": ["has_aadhaar", "aadhaar"],
    "aadhaar card": ["has_aadhaar", "aadhaar"],
    "electricity bill": ["has_electricity_bill", "electricity_bill", "electricity_connection"],
    "bank account": ["has_bank_account", "bank_account"],
    "bank passbook": ["has_bank_account", "bank_account"],
    "bank passbook / dbt account": ["has_bank_account", "bank_account"],
    "ration card": ["has_ration_card", "ration_card"],
    "ration card (nfsa / state)": ["has_ration_card", "ration_card"],
    "income certificate": ["has_income_certificate", "income_certificate"],
    "caste certificate": ["has_caste_certificate", "caste_certificate"],
    "caste / category certificate": ["has_caste_certificate", "caste_certificate"],
    "disability certificate": ["has_disability_certificate", "disability_certificate"],
    "disability / udid card": ["has_disability_certificate", "disability_certificate"],
    "land document": ["has_land_document", "land_document"],
    "land records": ["has_land_document", "land_document"],
    "land records (ror / 7/12 extract)": ["has_land_document", "land_document"],
}


def _parse_between_bounds(req_val_str: str, is_income: bool = False) -> Optional[Tuple[float, float]]:
    parts = re.split(r"\s*(?:,|\band\b|\.\.|-|–|—)\s*", req_val_str.strip(), maxsplit=1)
    if len(parts) != 2:
        return None
    if is_income:
        low = parse_income_range(parts[0])
        high = parse_income_range(parts[1])
    else:
        try:
            low = float(parts[0])
            high = float(parts[1])
        except (ValueError, TypeError):
            return None
    if low is None or high is None or low > high:
        return None
    return (low, high)


def _format_inr(amount: float) -> str:
    if amount.is_integer():
        return f"₹{int(amount):,}"
    return f"₹{amount:,.2f}"


def _format_interval_display(interval: Tuple[Optional[float], Optional[float]]) -> str:
    low, high = interval
    if low is not None and high is not None:
        if low == high:
            return _format_inr(low)
        return f"{_format_inr(low)} – {_format_inr(high)}"
    if low is not None:
        return f"Above {_format_inr(low)}"
    if high is not None:
        return f"Up to {_format_inr(high)}"
    return "Unknown"


def _evaluate_income_rule(
    field: str,
    op: str,
    req_val_str: str,
    profile: dict,
) -> Tuple[Optional[bool], str, Any, str, str]:
    raw_user = profile.get(f"{field}_raw")
    if raw_user is None or raw_user == "":
        raw_user = profile.get(field)

    interval = profile.get(f"{field}_interval")
    if isinstance(interval, list) and len(interval) == 2:
        interval = (interval[0], interval[1])
    if interval is None:
        interval = parse_income_interval(raw_user)

    if interval is None:
        return (
            None,
            "UNKNOWN",
            None,
            req_val_str,
            f"Annual income is missing or unverified for checking {field.replace('_', ' ')} {op} {req_val_str}.",
        )

    low, high = interval
    display_user = raw_user if raw_user not in (None, "") else _format_interval_display(interval)

    if op == "BETWEEN":
        bounds = _parse_between_bounds(req_val_str, is_income=True)
        if bounds is None:
            return (None, "UNKNOWN", display_user, req_val_str, f"Invalid income range rule '{req_val_str}'.")
        t_min, t_max = bounds
        if low is not None and high is not None and low >= t_min and high <= t_max:
            return (True, "PASS", display_user, req_val_str, f"Income ({_format_interval_display(interval)}) falls within {_format_inr(t_min)}–{_format_inr(t_max)}.")
        if (high is not None and high < t_min) or (low is not None and low > t_max):
            return (False, "FAIL", display_user, req_val_str, f"Income ({_format_interval_display(interval)}) is outside {_format_inr(t_min)}–{_format_inr(t_max)}.")
        return (
            None,
            "UNKNOWN",
            display_user,
            req_val_str,
            f"Income range ({_format_interval_display(interval)}) overlaps {_format_inr(t_min)}–{_format_inr(t_max)}; exact income is needed.",
        )

    target = parse_income_range(req_val_str)
    if target is None:
        try:
            target = float(req_val_str)
        except (ValueError, TypeError):
            return (None, "UNKNOWN", display_user, req_val_str, f"Unable to parse income threshold '{req_val_str}'.")

    target_fmt = _format_inr(target)
    user_fmt = _format_interval_display(interval)

    if op == "<=":
        if high is not None and high <= target:
            return (True, "PASS", display_user, str(target), f"Income ({user_fmt}) is at or below {target_fmt}.")
        if low is not None and low > target:
            return (False, "FAIL", display_user, str(target), f"Income ({user_fmt}) exceeds the {target_fmt} limit.")
        return (None, "UNKNOWN", display_user, str(target), f"Income range ({user_fmt}) overlaps {target_fmt}; exact income is needed.")

    if op == "<":
        if high is not None and high < target:
            return (True, "PASS", display_user, str(target), f"Income ({user_fmt}) is below {target_fmt}.")
        if low is not None and low >= target:
            return (False, "FAIL", display_user, str(target), f"Income ({user_fmt}) is not below {target_fmt}.")
        return (None, "UNKNOWN", display_user, str(target), f"Income range ({user_fmt}) overlaps {target_fmt}; exact income is needed.")

    if op == ">=":
        if low is not None and low >= target:
            return (True, "PASS", display_user, str(target), f"Income ({user_fmt}) meets minimum {target_fmt}.")
        if high is not None and high < target:
            return (False, "FAIL", display_user, str(target), f"Income ({user_fmt}) is below minimum {target_fmt}.")
        return (None, "UNKNOWN", display_user, str(target), f"Income range ({user_fmt}) overlaps {target_fmt}; exact income is needed.")

    if op == ">":
        if low is not None and low > target:
            return (True, "PASS", display_user, str(target), f"Income ({user_fmt}) exceeds {target_fmt}.")
        if high is not None and high <= target:
            return (False, "FAIL", display_user, str(target), f"Income ({user_fmt}) is not above {target_fmt}.")
        return (None, "UNKNOWN", display_user, str(target), f"Income range ({user_fmt}) overlaps {target_fmt}; exact income is needed.")

    if op in ("==", "EQUALS"):
        if low is not None and high is not None and low == high == target:
            return (True, "PASS", display_user, str(target), f"Income ({user_fmt}) equals {target_fmt}.")
        if (low is not None and low > target) or (high is not None and high < target):
            return (False, "FAIL", display_user, str(target), f"Income ({user_fmt}) does not equal {target_fmt}.")
        return (None, "UNKNOWN", display_user, str(target), f"Income range ({user_fmt}) overlaps {target_fmt}; exact income is needed.")

    if op in ("!=", "NOT_EQUALS"):
        if (low is not None and low > target) or (high is not None and high < target):
            return (True, "PASS", display_user, str(target), f"Income ({user_fmt}) is not {target_fmt}.")
        if low is not None and high is not None and low == high == target:
            return (False, "FAIL", display_user, str(target), f"Income ({user_fmt}) equals disallowed value {target_fmt}.")
        return (None, "UNKNOWN", display_user, str(target), f"Income range ({user_fmt}) overlaps {target_fmt}; exact income is needed.")

    return (None, "UNKNOWN", display_user, req_val_str, f"Unsupported operator '{op}' for income rule.")


def _evaluate_rule(rule: dict, profile: dict) -> Tuple[Optional[bool], str, Any, str, str]:
    """
    Evaluates a single rule dict against normalized profile.
    Returns: (is_passed_or_none, status_text, user_val, required_val, reason)
    """
    field = rule["field_name"]
    op = str(rule["operator"]).strip().upper()
    req_val_str = str(rule["field_value"]).strip()

    if "income" in field.lower():
        return _evaluate_income_rule(field, op, req_val_str, profile)

    user_val = profile.get(field)
    label = field.replace("_", " ")

    if user_val is None or (isinstance(user_val, str) and user_val.strip().lower() in UNINFORMATIVE_STRINGS):
        return (
            None,
            "UNKNOWN",
            None,
            req_val_str,
            f"Missing {label}; cannot evaluate requirement ({label} {op} {req_val_str}).",
        )

    if isinstance(user_val, str) and user_val.strip().lower() == "not sure":
        allowed_tokens = [x.strip().lower() for x in req_val_str.split(",")]
        if not (op in ("IN", "NOT_IN", "==", "EQUALS") and "not sure" in allowed_tokens):
            return (
                None,
                "UNKNOWN",
                user_val,
                req_val_str,
                f"{label.capitalize()} is marked 'Not sure'; cannot confirm requirement ({label} {op} {req_val_str}).",
            )

    if op in (">=", "<=", ">", "<", "BETWEEN"):
        if isinstance(user_val, bool):
            return (None, "UNKNOWN", user_val, req_val_str, f"Invalid numeric value for {label}.")
        try:
            num_user = float(user_val)
        except (ValueError, TypeError):
            return (None, "UNKNOWN", user_val, req_val_str, f"Non-numeric {label} value '{user_val}' cannot be compared.")

        if field == "age" and not (0 <= num_user <= 150):
            return (None, "UNKNOWN", user_val, req_val_str, f"Age value '{user_val}' is outside valid range (0–150).")

        if op == "BETWEEN":
            bounds = _parse_between_bounds(req_val_str, is_income=False)
            if bounds is None:
                return (None, "UNKNOWN", user_val, req_val_str, f"Invalid range rule '{req_val_str}' for {label}.")
            b_min, b_max = bounds
            passed = b_min <= num_user <= b_max
            reason = (
                f"{label.capitalize()} ({user_val}) is within {b_min:g}–{b_max:g}."
                if passed
                else f"{label.capitalize()} ({user_val}) is outside {b_min:g}–{b_max:g}."
            )
            return (passed, "PASS" if passed else "FAIL", user_val, req_val_str, reason)

        try:
            num_req = float(req_val_str)
        except (ValueError, TypeError):
            return (None, "UNKNOWN", user_val, req_val_str, f"Invalid threshold '{req_val_str}' for {label}.")

        if op == ">=":
            passed = num_user >= num_req
            reason = f"{label.capitalize()} ({user_val}) meets minimum {req_val_str}." if passed else f"{label.capitalize()} ({user_val}) is below minimum {req_val_str}."
        elif op == "<=":
            passed = num_user <= num_req
            reason = f"{label.capitalize()} ({user_val}) is within limit {req_val_str}." if passed else f"{label.capitalize()} ({user_val}) exceeds maximum {req_val_str}."
        elif op == ">":
            passed = num_user > num_req
            reason = f"{label.capitalize()} ({user_val}) is greater than {req_val_str}." if passed else f"{label.capitalize()} ({user_val}) must be greater than {req_val_str}."
        else:
            passed = num_user < num_req
            reason = f"{label.capitalize()} ({user_val}) is less than {req_val_str}." if passed else f"{label.capitalize()} ({user_val}) must be less than {req_val_str}."
        return (passed, "PASS" if passed else "FAIL", user_val, req_val_str, reason)

    user_str = str(user_val).strip().lower()
    if op in ("==", "EQUALS"):
        if field == "age":
            try:
                num_user = float(user_val)
                if not (0 <= num_user <= 150):
                    return (None, "UNKNOWN", user_val, req_val_str, f"Age '{user_val}' is outside valid range (0–150).")
                passed = num_user == float(req_val_str)
            except (ValueError, TypeError):
                return (None, "UNKNOWN", user_val, req_val_str, f"Invalid age value '{user_val}'.")
        else:
            passed = user_str == req_val_str.lower()
        reason = f"{label.capitalize()} ({user_val}) matches '{req_val_str}'." if passed else f"{label.capitalize()} ({user_val}) does not match required '{req_val_str}'."
        return (passed, "PASS" if passed else "FAIL", user_val, req_val_str, reason)

    if op in ("!=", "NOT_EQUALS"):
        passed = user_str != req_val_str.lower()
        reason = f"{label.capitalize()} ({user_val}) satisfies exclusion (!= {req_val_str})." if passed else f"{label.capitalize()} ({user_val}) is excluded ({req_val_str})."
        return (passed, "PASS" if passed else "FAIL", user_val, req_val_str, reason)

    if op == "IN":
        allowed = [x.strip().lower() for x in req_val_str.split(",") if x.strip()]
        passed = user_str in allowed
        reason = f"{label.capitalize()} ({user_val}) is in allowed set ({req_val_str})." if passed else f"{label.capitalize()} ({user_val}) is not in allowed values ({req_val_str})."
        return (passed, "PASS" if passed else "FAIL", user_val, req_val_str, reason)

    if op == "NOT_IN":
        disallowed = [x.strip().lower() for x in req_val_str.split(",") if x.strip()]
        passed = user_str not in disallowed
        reason = f"{label.capitalize()} ({user_val}) is not excluded." if passed else f"{label.capitalize()} ({user_val}) is in excluded list ({req_val_str})."
        return (passed, "PASS" if passed else "FAIL", user_val, req_val_str, reason)

    return (None, "UNKNOWN", user_val, req_val_str, f"Unsupported rule operator '{op}' for {label}.")


def evaluate_eligibility(
    scheme: dict,
    rules: list[dict],
    documents: list[dict],
    profile: dict,
    user_documents: Optional[List[str]] = None
) -> dict:
    """
    Evaluates a scheme against user profile deterministically.
    - Mandatory rules (is_mandatory=True): Failure causes NOT_ELIGIBLE.
    - Missing mandatory rule inputs cause INSUFFICIENT_INFORMATION (unless another mandatory rule failed).
    - Optional rules (is_mandatory=False): Failure or unknown does NOT disqualify user.
    - Missing data NEVER silently counts as a pass or fail.
    """
    condition_results = []
    passed_conditions = []
    failed_conditions = []
    failed_mandatory_conditions = []
    failed_optional_conditions = []
    unknown_conditions = []
    missing_info = []
    missing_optional_info = []

    total_mandatory_rules = 0
    passed_mandatory_rules = 0
    total_optional_rules = 0
    passed_optional_rules = 0

    scheme_state = (scheme.get("state") or "All India").strip()
    raw_user_state = profile.get("state")
    user_state = "" if (raw_user_state is None or str(raw_user_state).strip().lower() in UNINFORMATIVE_STRINGS) else str(raw_user_state).strip()

    if scheme_state and scheme_state.lower() != "all india":
        total_mandatory_rules += 1
        if not user_state:
            cond_state = {
                "field": "state",
                "user_value": None,
                "required": scheme_state,
                "status": "UNKNOWN",
                "is_mandatory": True,
                "description": f"Scheme is restricted to {scheme_state}; state of residence is required.",
                "reason": f"Your state is not provided; this scheme is restricted to {scheme_state}.",
            }
            condition_results.append(cond_state)
            unknown_conditions.append(cond_state)
            missing_info.append("state")
        elif scheme_state.lower() != user_state.lower():
            cond_state = {
                "field": "state",
                "user_value": user_state,
                "required": scheme_state,
                "status": "FAIL",
                "is_mandatory": True,
                "description": f"Scheme is restricted to {scheme_state} (your state: {user_state})",
                "reason": f"Scheme is restricted to {scheme_state}, but your state is {user_state}.",
            }
            condition_results.append(cond_state)
            failed_conditions.append(cond_state)
            failed_mandatory_conditions.append(cond_state)
        else:
            passed_mandatory_rules += 1
            cond_state = {
                "field": "state",
                "user_value": user_state,
                "required": scheme_state,
                "status": "PASS",
                "is_mandatory": True,
                "description": f"Resident of eligible state ({scheme_state})",
                "reason": f"Your state ({user_state}) matches scheme requirement ({scheme_state}).",
            }
            condition_results.append(cond_state)
            passed_conditions.append(cond_state)

    for rule in rules:
        is_mandatory = bool(rule.get("is_mandatory", True))
        if is_mandatory:
            total_mandatory_rules += 1
        else:
            total_optional_rules += 1

        passed, status_text, user_val, req_val, reason = _evaluate_rule(rule, profile)

        cond_item = {
            "field": rule["field_name"],
            "user_value": user_val,
            "required": req_val,
            "status": status_text,
            "is_mandatory": is_mandatory,
            "description": rule.get("raw_condition_text") or rule.get("raw_text") or f"{rule['field_name']} {rule['operator']} {req_val}",
            "reason": reason,
        }
        condition_results.append(cond_item)

        if status_text == "UNKNOWN":
            unknown_conditions.append(cond_item)
            if is_mandatory:
                if rule["field_name"] not in missing_info:
                    missing_info.append(rule["field_name"])
            else:
                if rule["field_name"] not in missing_optional_info:
                    missing_optional_info.append(rule["field_name"])
        elif passed:
            passed_conditions.append(cond_item)
            if is_mandatory:
                passed_mandatory_rules += 1
            else:
                passed_optional_rules += 1
        else:
            failed_conditions.append(cond_item)
            if is_mandatory:
                failed_mandatory_conditions.append(cond_item)
            else:
                failed_optional_conditions.append(cond_item)

    if failed_mandatory_conditions:
        overall_status = "NOT_ELIGIBLE"
    elif missing_info:
        overall_status = "INSUFFICIENT_INFORMATION"
    else:
        overall_status = "ELIGIBLE"

    if overall_status == "ELIGIBLE":
        if total_mandatory_rules == 0:
            mandatory_score = 85
        else:
            mandatory_score = int((passed_mandatory_rules / total_mandatory_rules) * 85)

        if total_optional_rules > 0:
            optional_bonus = int((passed_optional_rules / total_optional_rules) * 15)
        else:
            optional_bonus = 15

        match_score = max(75, min(100, mandatory_score + optional_bonus))
    elif overall_status == "INSUFFICIENT_INFORMATION":
        denom = max(1, total_mandatory_rules)
        known_ratio = passed_mandatory_rules / denom
        match_score = max(40, min(70, int(40 + known_ratio * 30)))
    else:
        denom = max(1, total_mandatory_rules + total_optional_rules)
        match_score = max(10, min(50, int((passed_mandatory_rules / denom) * 50)))

    doc_results = []
    available_docs_count = 0
    missing_documents = []
    unknown_documents = []
    has_missing_mandatory_doc = False
    has_unknown_mandatory_doc = False
    user_docs_set = {d.strip().lower() for d in (user_documents or []) if isinstance(d, str) and d.strip()}

    for doc in documents:
        doc_name = doc["document_name"].strip()
        doc_lower = doc_name.lower()
        is_mandatory_doc = bool(doc.get("is_mandatory", True))

        is_in_explicit_list = False
        if doc_lower in user_docs_set:
            is_in_explicit_list = True
        elif doc_lower in ("aadhaar", "aadhaar card"):
            is_in_explicit_list = ("aadhaar" in user_docs_set or "aadhaar card" in user_docs_set)
        elif doc_lower in ("electricity bill", "electricity_bill"):
            is_in_explicit_list = ("electricity bill" in user_docs_set or "electricity" in user_docs_set)
        elif doc_lower in ("bank account", "bank passbook", "bank passbook / dbt account"):
            is_in_explicit_list = any(x in user_docs_set for x in ("bank account", "bank passbook", "bank passbook / dbt account"))
        elif doc_lower in ("land document", "land records", "land records (ror / 7/12 extract)"):
            is_in_explicit_list = any(x in user_docs_set for x in ("land document", "land records", "land records (ror / 7/12 extract)"))

        doc_state: Optional[bool] = None
        if is_in_explicit_list:
            doc_state = True
        else:
            candidate_keys = list(DOCUMENT_FIELD_MAPPING.get(doc_lower, [f"has_{doc_lower.replace(' ', '_')}"]))
            if doc_name not in candidate_keys:
                candidate_keys.append(doc_name)
            saw_explicit_false = False
            for key in candidate_keys:
                parsed = parse_doc_availability(profile.get(key))
                if parsed is True:
                    doc_state = True
                    break
                if parsed is False:
                    saw_explicit_false = True
            if doc_state is None and saw_explicit_false:
                doc_state = False

        if doc_state is True:
            available_docs_count += 1
            doc_status = "AVAILABLE"
            cond_status = "PASS"
            doc_reason = f"{doc_name} is marked as available."
        elif doc_state is False:
            doc_status = "MISSING"
            cond_status = "FAIL"
            doc_reason = f"{doc_name} is marked as unavailable/missing."
            missing_documents.append(doc_name)
            if is_mandatory_doc:
                has_missing_mandatory_doc = True
        else:
            doc_status = "UNKNOWN"
            cond_status = "UNKNOWN"
            doc_reason = f"Availability of {doc_name} has not been confirmed."
            unknown_documents.append(doc_name)
            if is_mandatory_doc:
                has_unknown_mandatory_doc = True

        doc_results.append({
            "name": doc_name,
            "is_mandatory": is_mandatory_doc,
            "is_available": doc_state,
            "status": doc_status,
            "condition_status": cond_status,
            "reason": doc_reason,
        })

    if has_missing_mandatory_doc:
        document_readiness_status = "MISSING_REQUIRED"
    elif has_unknown_mandatory_doc:
        document_readiness_status = "UNKNOWN"
    else:
        document_readiness_status = "READY"

    doc_readiness_score = 100 if not documents else int((available_docs_count / len(documents)) * 100)

    return {
        "scheme_id": scheme.get("id"),
        "external_scheme_id": scheme.get("external_scheme_id"),
        "scheme_name": scheme.get("name"),
        "category": scheme.get("category"),
        "benefit": scheme.get("benefits"),
        "status": overall_status,
        "match_score": match_score,
        "condition_results": condition_results,
        "passed_conditions": passed_conditions,
        "failed_conditions": failed_conditions,
        "failed_mandatory_conditions": failed_mandatory_conditions,
        "failed_optional_conditions": failed_optional_conditions,
        "unknown_conditions": unknown_conditions,
        "missing_information": missing_info,
        "missing_optional_information": missing_optional_info,
        "document_readiness_score": doc_readiness_score,
        "document_readiness_status": document_readiness_status,
        "missing_documents": missing_documents,
        "unknown_documents": unknown_documents,
        "documents": doc_results,
    }


class EligibilityResult:
    def __init__(self, data: dict):
        self.data = data

    def to_dict(self) -> dict:
        return self.data


class EligibilityEngine:
    def evaluate_scheme(
        self,
        scheme: dict,
        profile: dict,
        user_documents: Optional[List[str]] = None
    ) -> EligibilityResult:
        rules = scheme.get("rules", [])
        documents = scheme.get("documents", [])
        res = evaluate_eligibility(scheme, rules, documents, profile, user_documents)
        return EligibilityResult(res)
