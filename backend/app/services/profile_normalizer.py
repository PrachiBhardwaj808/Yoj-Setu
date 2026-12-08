# app/services/profile_normalizer.py
#
# Maps user profile fields into a clean, normalized structure for rule evaluation.
# Never fabricates missing age, income, location, social attributes, or document availability.

import re
from datetime import datetime, timezone
from typing import Any, Optional, Tuple


UNINFORMATIVE_STRINGS = frozenset({
    "",
    "prefer not to say",
    "not specified",
    "n/a",
    "na",
    "none",
    "unknown",
    "null",
    "undefined",
})


def _is_uninformative(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str):
        return val.strip().lower() in UNINFORMATIVE_STRINGS
    return False


def _clean_optional_str(val: Any, capitalize: bool = False) -> Optional[str]:
    if _is_uninformative(val):
        return None
    s = str(val).strip()
    if capitalize:
        return s.capitalize()
    return s


def parse_income_interval(income_val: Any) -> Optional[Tuple[Optional[float], Optional[float]]]:
    """
    Parses income values and range strings into a numeric interval (min_inr, max_inr).
    - Exact numeric values (80000, '₹1,50,000', '1.5 lakh') -> (val, val)
    - Closed ranges ('₹1–2.5 lakh', '2.5-5 lakh') -> (low_inr, high_inr)
    - Upper-bounded ('Below ₹1 lakh', 'under 2 lakh') -> (0.0, high_inr)
    - Lower-bounded ('Above ₹10 lakh') -> (low_inr, None)
    - Missing, empty, negative, or uninformative values -> None
    """
    if income_val is None or isinstance(income_val, bool):
        return None
    if isinstance(income_val, (int, float)):
        val = float(income_val)
        if val < 0:
            return None
        return (val, val)

    s = str(income_val).strip()
    if _is_uninformative(s) or s.lower() == "not sure":
        return None

    s_norm = s.replace("–", "-").replace("—", "-").lower()

    def _unit_multiplier(text: str, raw_num: float) -> float:
        if "crore" in text or re.search(r"\bcr\b", text):
            return raw_num * 10000000.0
        if "lakh" in text or "lac" in text:
            return raw_num * 100000.0
        if raw_num <= 100 and ("-" in text or "below" in text or "under" in text or "above" in text):
            return raw_num * 100000.0
        return raw_num

    range_match = re.search(
        r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*-\s*(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(lakh|lac|lakhs|lacs|crore|cr|crores)?",
        s_norm,
    )
    if range_match:
        low_raw = float(range_match.group(1))
        high_raw = float(range_match.group(2))
        unit_hint = range_match.group(3) or s_norm
        if "crore" in unit_hint or re.search(r"\bcr\b", unit_hint):
            low, high = low_raw * 10000000.0, high_raw * 10000000.0
        elif "lakh" in unit_hint or "lac" in unit_hint or high_raw <= 100:
            low, high = low_raw * 100000.0, high_raw * 100000.0
        else:
            low, high = low_raw, high_raw
        if low > high:
            return None
        return (low, high)

    below_match = re.search(
        r"(?:below|under|<=|<|less than|up to|upto)\s*(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(lakh|lac|lakhs|lacs|crore|cr|crores)?",
        s_norm,
    )
    if below_match:
        raw_val = float(below_match.group(1))
        high = _unit_multiplier(below_match.group(2) or s_norm, raw_val)
        return (0.0, high)

    above_match = re.search(
        r"(?:above|over|>=|>|greater than|more than)\s*(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(lakh|lac|lakhs|lacs|crore|cr|crores)?",
        s_norm,
    )
    if above_match:
        raw_val = float(above_match.group(1))
        low = _unit_multiplier(above_match.group(2) or s_norm, raw_val)
        return (low, None)

    lakh_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lac|lakhs|lacs)", s_norm)
    if lakh_match:
        val = float(lakh_match.group(1)) * 100000.0
        return (val, val)

    crore_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr|crores)", s_norm)
    if crore_match:
        val = float(crore_match.group(1)) * 10000000.0
        return (val, val)

    clean_num = re.sub(r"[₹,\s]|rs\.?|inr", "", s_norm)
    try:
        val = float(clean_num)
        if val < 0:
            return None
        return (val, val)
    except ValueError:
        return None


def parse_income_range(income_val: Any) -> Optional[float]:
    """
    Parses income values and range strings into a single numeric float in INR
    (upper bound for closed ranges; None for missing/invalid).
    Retained for scalar compatibility; eligibility engine uses parse_income_interval.
    """
    interval = parse_income_interval(income_val)
    if interval is None:
        return None
    low, high = interval
    if high is not None:
        return high
    if low is not None:
        return low * 1.5
    return None


def parse_doc_availability(val: Any) -> Optional[bool]:
    """
    Tri-state parser for document availability indicators:
    - True: explicitly available ('Yes', True, 'available', 'verified', '1')
    - False: explicitly unavailable ('No', False, 'not available', 'missing', '0')
    - None: unknown / unprovided ('Not sure', 'In progress', 'pending', 'Not applicable', '', None)
    """
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val > 0
    if isinstance(val, str):
        cleaned = val.strip().lower()
        if cleaned in ("yes", "true", "1", "available", "verified", "y"):
            return True
        if cleaned in ("no", "false", "0", "not available", "missing", "unavailable", "n"):
            return False
        return None
    return None


def _parse_age(raw_age: Any, raw_dob: Any) -> Optional[int]:
    """Parses valid age (0..150) from age or date_of_birth without fabricating a default."""
    if raw_age is not None and raw_age != "" and not isinstance(raw_age, bool):
        try:
            age_num = int(float(str(raw_age).strip()))
            if 0 <= age_num <= 150:
                return age_num
            return None
        except (ValueError, TypeError):
            return None

    if raw_dob and isinstance(raw_dob, str) and raw_dob.strip():
        try:
            birth = datetime.strptime(raw_dob.strip()[:10], "%Y-%m-%d").date()
            today = datetime.now(timezone.utc).date()
            if birth > today:
                return None
            age_num = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
            if 0 <= age_num <= 150:
                return age_num
        except ValueError:
            return None

    return None


def _parse_non_negative_int(val: Any, min_val: int = 0) -> Optional[int]:
    if val is None or val == "" or isinstance(val, bool):
        return None
    try:
        parsed = int(float(str(val).strip()))
        return parsed if parsed >= min_val else None
    except (ValueError, TypeError):
        return None


def normalize_profile(profile_dict: dict) -> dict:
    """
    Takes raw profile data dictionary and returns normalized key-value structure.
    Missing or uninformative values are preserved as None rather than fabricated.
    Idempotent when called multiple times.
    """
    if not isinstance(profile_dict, dict):
        profile_dict = {}

    age = _parse_age(profile_dict.get("age"), profile_dict.get("date_of_birth"))

    raw_hh_income = profile_dict.get("annual_household_income_raw")
    if _is_uninformative(raw_hh_income):
        raw_hh_income = profile_dict.get("annual_household_income")
    if _is_uninformative(raw_hh_income):
        raw_hh_income = profile_dict.get("annual_income")

    hh_income_interval = profile_dict.get("annual_household_income_interval")
    if hh_income_interval is None and not _is_uninformative(raw_hh_income):
        hh_income_interval = parse_income_interval(raw_hh_income)
    elif isinstance(hh_income_interval, list) and len(hh_income_interval) == 2:
        hh_income_interval = (hh_income_interval[0], hh_income_interval[1])

    hh_income_num = parse_income_range(raw_hh_income)

    raw_bpl = profile_dict.get("bpl_status")
    bpl_status = None if _is_uninformative(raw_bpl) else str(raw_bpl).strip()

    raw_elec = (
        profile_dict.get("has_electricity_bill")
        if profile_dict.get("has_electricity_bill") is not None and profile_dict.get("has_electricity_bill") != ""
        else profile_dict.get("electricity_bill")
        if profile_dict.get("electricity_bill") is not None and profile_dict.get("electricity_bill") != ""
        else profile_dict.get("electricity_connection")
    )

    normalized = {
        "age": age,
        "gender": _clean_optional_str(profile_dict.get("gender"), capitalize=True),
        "state": _clean_optional_str(profile_dict.get("state")),
        "district": _clean_optional_str(profile_dict.get("district")),
        "rural_urban": _clean_optional_str(profile_dict.get("rural_urban"), capitalize=True),
        "occupation": _clean_optional_str(profile_dict.get("occupation")),
        "annual_household_income": hh_income_num,
        "annual_income": hh_income_num,
        "annual_household_income_raw": None if _is_uninformative(raw_hh_income) else raw_hh_income,
        "annual_household_income_interval": hh_income_interval,
        "annual_income_interval": hh_income_interval,
        "land_ownership": _clean_optional_str(profile_dict.get("land_ownership")),
        "land_holding": _clean_optional_str(profile_dict.get("land_holding")),
        "social_category": _clean_optional_str(profile_dict.get("social_category")),
        "disability_status": _clean_optional_str(profile_dict.get("disability_status")),
        "bpl_status": bpl_status,
        "minority_status": _clean_optional_str(profile_dict.get("minority_status")),
        "marital_status": _clean_optional_str(profile_dict.get("marital_status")),
        "family_size": _parse_non_negative_int(profile_dict.get("family_size"), min_val=1),
        "children_count": _parse_non_negative_int(profile_dict.get("children_count"), min_val=0),
        "housing_status": _clean_optional_str(profile_dict.get("housing_status")),
        "has_aadhaar": parse_doc_availability(profile_dict.get("has_aadhaar")),
        "has_electricity_bill": parse_doc_availability(raw_elec),
        "has_bank_account": parse_doc_availability(profile_dict.get("has_bank_account")),
        "has_ration_card": parse_doc_availability(profile_dict.get("has_ration_card")),
        "has_income_certificate": parse_doc_availability(profile_dict.get("has_income_certificate")),
        "has_caste_certificate": parse_doc_availability(profile_dict.get("has_caste_certificate")),
        "has_disability_certificate": parse_doc_availability(profile_dict.get("has_disability_certificate")),
        "has_land_document": parse_doc_availability(profile_dict.get("has_land_document")),
    }

    for k, v in profile_dict.items():
        if k not in normalized:
            normalized[k] = v

    return normalized
