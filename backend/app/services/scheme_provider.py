# app/services/scheme_provider.py
#
# Provider architecture separating Official Government APIs from Mock Development Providers.

import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

import httpx

from app import config

logger = logging.getLogger(__name__)


class BaseSchemeProvider(ABC):
    """Abstract base class for government scheme providers."""

    @abstractmethod
    def fetch_all_schemes(self) -> list[dict]:
        """Fetches raw scheme records with metadata, rules, and documents."""
        pass


class OfficialSchemeProvider(BaseSchemeProvider):
    """
    Production provider consuming the authorized official myScheme versioned APIs:
    - Search API (`GET {base}/search/v6/schemes` with pagination `from` & `size`, `lang=en`)
    - Schemes Detail API (`GET {base}/schemes/v6/public/schemes/{slug}?lang=en`)
    Requires `x-api-key` header configured in backend/.env (`MYSCHEME_API_KEY`).
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout_seconds: float = 15.0,
        page_size: int = 50,
        max_pages: int = 20,
    ):
        self.base_url = (base_url or config.MYSCHEME_API_BASE_URL).rstrip("/")
        self.api_key = (api_key if api_key is not None else config.MYSCHEME_API_KEY).strip()
        self.timeout_seconds = timeout_seconds
        self.page_size = page_size
        self.max_pages = max_pages

    def _headers(self) -> Dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "Accept": "application/json",
        }

    def _normalize_scheme_item(self, item: Dict[str, Any], detail: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        fields = item.get("fields") if isinstance(item.get("fields"), dict) else item
        detail_data = (detail or {}).get("data") if isinstance((detail or {}).get("data"), dict) else (detail or {})
        en_detail = detail_data.get("en") if isinstance(detail_data.get("en"), dict) else detail_data
        basic = en_detail.get("basicDetails") if isinstance(en_detail.get("basicDetails"), dict) else en_detail
        content = en_detail.get("schemeContent") if isinstance(en_detail.get("schemeContent"), dict) else en_detail

        slug = str(
            fields.get("slug")
            or item.get("slug")
            or detail_data.get("slug")
            or fields.get("schemeId")
            or item.get("id")
            or ""
        ).strip()
        name = str(
            basic.get("schemeName")
            or fields.get("schemeName")
            or fields.get("name")
            or ""
        ).strip()
        if not slug or not name:
            return None

        ext_id = f"MYSCHEME-{slug}" if not slug.upper().startswith(("SCH-", "MYSCHEME-")) else slug
        category_raw = basic.get("schemeCategory") or fields.get("schemeCategory") or fields.get("category") or "General"
        if isinstance(category_raw, list) and category_raw:
            first_cat = category_raw[0]
            category = str(first_cat.get("categoryName") if isinstance(first_cat, dict) else first_cat)
        else:
            category = str(category_raw)

        ministry = basic.get("nodalMinistryName") or fields.get("nodalMinistryName") or fields.get("department") or "Government of India"
        if isinstance(ministry, dict):
            ministry = ministry.get("label") or ministry.get("name") or "Government of India"

        level = basic.get("level") or fields.get("level") or "Central"
        if isinstance(level, dict):
            level = level.get("label") or "Central"

        state = fields.get("state") or basic.get("state") or "All India"
        if isinstance(state, list):
            state = ", ".join(str(s.get("label") if isinstance(s, dict) else s) for s in state[:3]) or "All India"
        elif isinstance(state, dict):
            state = state.get("label") or "All India"

        description = str(
            content.get("briefDescription")
            or fields.get("briefDescription")
            or fields.get("description")
            or ""
        ).strip()
        benefits = str(
            content.get("benefits")
            or fields.get("benefits")
            or description[:180]
        ).strip()

        portal_url = f"https://www.myscheme.gov.in/schemes/{slug}"
        app_url = str(
            content.get("applicationUrl")
            or basic.get("officialPortalUrl")
            or portal_url
        ).strip()

        # Extract structured documents if present
        docs: List[Dict[str, Any]] = []
        raw_docs = en_detail.get("documents_required") or detail_data.get("documents") or []
        if isinstance(raw_docs, list):
            for d in raw_docs:
                if isinstance(d, dict) and d.get("documentName"):
                    docs.append({
                        "document_name": str(d["documentName"]).strip(),
                        "is_mandatory": bool(d.get("isMandatory", True)),
                        "description": str(d.get("description") or "").strip(),
                    })
                elif isinstance(d, str) and d.strip():
                    docs.append({"document_name": d.strip(), "is_mandatory": True, "description": ""})

        return {
            "external_scheme_id": ext_id,
            "name": name,
            "description": description or name,
            "benefits": benefits or "See official myScheme portal for benefit details.",
            "category": category,
            "government_level": str(level),
            "state": str(state),
            "department": str(ministry),
            "source_url": portal_url,
            "source_name": "myScheme Official API",
            "application_url": app_url,
            "application_method": "Online",
            "status": "Active",
            "rules": [],
            "documents": docs,
        }

    def fetch_scheme_details(self, client: httpx.Client, slug: str) -> Optional[Dict[str, Any]]:
        try:
            resp = client.get(
                f"{self.base_url}/schemes/v6/public/schemes/{slug}",
                params={"lang": "en"},
                headers=self._headers(),
            )
            if resp.status_code == 200:
                data = resp.json()
                return data if isinstance(data, dict) else None
        except Exception as exc:
            logger.warning("Failed to fetch myScheme details for '%s': %s", slug, exc)
        return None

    def fetch_all_schemes(self) -> list[dict]:
        if not self.api_key:
            raise RuntimeError(
                "Official myScheme API key (MYSCHEME_API_KEY) is not configured in backend/.env. "
                "Register on API Setu / myScheme and set MYSCHEME_API_KEY, or use SCHEME_PROVIDER=mock for development."
            )

        collected: List[Dict[str, Any]] = []
        seen_ids = set()

        with httpx.Client(timeout=self.timeout_seconds) as client:
            for page in range(self.max_pages):
                offset = page * self.page_size
                resp = client.get(
                    f"{self.base_url}/search/v6/schemes",
                    params={"lang": "en", "from": offset, "size": self.page_size},
                    headers=self._headers(),
                )
                if resp.status_code in (401, 403):
                    raise RuntimeError("myScheme API rejected authorization credentials (401/403). Verify MYSCHEME_API_KEY.")
                resp.raise_for_status()

                payload = resp.json()
                if not isinstance(payload, dict):
                    raise ValueError("Invalid myScheme API response: expected JSON object.")

                data_node = payload.get("data") if isinstance(payload.get("data"), dict) else payload
                items = (
                    data_node.get("hits", {}).get("items")
                    if isinstance(data_node.get("hits"), dict)
                    else data_node.get("schemes") or data_node.get("items") or []
                )
                if not isinstance(items, list) or not items:
                    break

                for item in items:
                    if not isinstance(item, dict):
                        continue
                    fields = item.get("fields") if isinstance(item.get("fields"), dict) else item
                    slug = str(fields.get("slug") or item.get("slug") or "").strip()
                    detail = self.fetch_scheme_details(client, slug) if slug else None
                    normalized = self._normalize_scheme_item(item, detail=detail)
                    if normalized and normalized["external_scheme_id"] not in seen_ids:
                        seen_ids.add(normalized["external_scheme_id"])
                        collected.append(normalized)

                if len(items) < self.page_size:
                    break

        return collected


class MockSchemeProvider(BaseSchemeProvider):
    """
    Development/demo provider returning sample Indian welfare schemes.
    All records are explicitly flagged as demo data with `verification_status='needs_review'`
    because simplified eligibility rules require verification against official scheme guidelines.
    """

    def fetch_all_schemes(self) -> list[dict]:
        schemes = [
            {
                "external_scheme_id": "SCH-PM-KISAN-001",
                "name": "PM Kisan Samman Nidhi",
                "description": "Direct income support of ₹6,000 per year in three equal installments to small and marginal landholding farmer families.",
                "benefits": "₹6,000 / year direct transfer",
                "category": "Agriculture",
                "government_level": "Central",
                "state": "All India",
                "department": "Ministry of Agriculture & Farmers Welfare",
                "source_url": "https://pmkisan.gov.in",
                "source_name": "PM Kisan Portal",
                "application_url": "https://pmkisan.gov.in/RegistrationForm.aspx",
                "application_method": "Online",
                "status": "Active",
                "verification_status": "needs_review",
                "is_demo_data": True,
                "last_checked_date": "2026-12-08T00:00:00Z",
                "rule_version": "1.0-demo",
                "trust_note": "Demo ruleset: simplified occupation/income check; official PM-KISAN eligibility requires cultivable landholding records and excludes institutional/taxpayer categories.",
                "rules": [
                    {"field_name": "occupation", "operator": "IN", "field_value": "Farmer,Agricultural worker", "is_mandatory": True, "raw_text": "Must be a landholding farmer or agricultural worker"},
                    {"field_name": "annual_household_income", "operator": "<=", "field_value": "800000", "is_mandatory": True, "raw_text": "Annual household income below ₹8,00,000"}
                ],
                "documents": [
                    {"document_name": "Aadhaar Card", "is_mandatory": True, "description": "Mandatory for biometric/OTP KYC"},
                    {"document_name": "Bank Account", "is_mandatory": True, "description": "Jan Dhan / Savings account for DBT"},
                    {"document_name": "Land Document", "is_mandatory": True, "description": "RoR / Khasra land record copy"}
                ]
            },
            {
                "external_scheme_id": "SCH-AYUSHMAN-002",
                "name": "Ayushman Bharat (PM-JAY)",
                "description": "Health coverage of ₹5 Lakhs per family per year for secondary and tertiary care hospitalization across impaneled hospitals.",
                "benefits": "₹5 Lakhs health cover / year",
                "category": "Health",
                "government_level": "Central",
                "state": "All India",
                "department": "National Health Authority",
                "source_url": "https://pmjay.gov.in",
                "source_name": "PM-JAY Portal",
                "application_url": "https://setu.pmjay.gov.in",
                "application_method": "Online",
                "status": "Active",
                "verification_status": "needs_review",
                "is_demo_data": True,
                "last_checked_date": "2026-12-08T00:00:00Z",
                "rule_version": "1.0-demo",
                "trust_note": "Demo ruleset: uses an approximate income cap; official PM-JAY eligibility is determined by SECC 2011 deprivation/occupational criteria and state-specific extensions.",
                "rules": [
                    {"field_name": "annual_household_income", "operator": "<=", "field_value": "500000", "is_mandatory": True, "raw_text": "Annual household income under ₹5,00,000"},
                    {"field_name": "bpl_status", "operator": "IN", "field_value": "Yes,Not sure", "is_mandatory": False, "raw_text": "BPL or SECC 2011 priority household list"}
                ],
                "documents": [
                    {"document_name": "Aadhaar Card", "is_mandatory": True, "description": "ID verification for e-card generation"},
                    {"document_name": "Ration Card", "is_mandatory": False, "description": "Family identity proof"}
                ]
            },
            {
                "external_scheme_id": "SCH-SURYA-GHAR-003",
                "name": "PM Surya Ghar: Muft Bijli Yojana",
                "description": "Subsidy up to ₹78,000 for rooftop solar installation to provide up to 300 units free electricity per month.",
                "benefits": "Up to ₹78,000 solar subsidy",
                "category": "Housing & Solar",
                "government_level": "Central",
                "state": "All India",
                "department": "Ministry of New and Renewable Energy",
                "source_url": "https://pmsuryaghar.gov.in",
                "source_name": "National Portal for Rooftop Solar",
                "application_url": "https://pmsuryaghar.gov.in",
                "application_method": "Online",
                "status": "Active",
                "verification_status": "needs_review",
                "is_demo_data": True,
                "last_checked_date": "2026-12-08T00:00:00Z",
                "rule_version": "1.0-demo",
                "trust_note": "Demo ruleset: simplified housing ownership rule; official eligibility requires Indian citizenship, residential ownership with suitable roof, and a valid electricity connection.",
                "rules": [
                    {"field_name": "housing_status", "operator": "IN", "field_value": "Own house,Government housing", "is_mandatory": True, "raw_text": "Must own house suitable for rooftop solar panel placement"}
                ],
                "documents": [
                    {"document_name": "Aadhaar Card", "is_mandatory": True, "description": "Applicant Identity Proof"},
                    {"document_name": "Electricity Bill", "is_mandatory": True, "description": "Recent DISCOM electricity consumer bill"}
                ]
            },
            {
                "external_scheme_id": "SCH-POST-MATRIC-004",
                "name": "Post-Matric Scholarship Scheme",
                "description": "100% tuition fee reimbursement and maintenance allowance for students pursuing Class 11 through university studies.",
                "benefits": "100% tuition + allowance",
                "category": "Education",
                "government_level": "Central",
                "state": "All India",
                "department": "Ministry of Social Justice & Empowerment",
                "source_url": "https://scholarships.gov.in",
                "source_name": "National Scholarship Portal",
                "application_url": "https://scholarships.gov.in",
                "application_method": "Online",
                "status": "Active",
                "verification_status": "needs_review",
                "is_demo_data": True,
                "last_checked_date": "2026-12-08T00:00:00Z",
                "rule_version": "1.0-demo",
                "trust_note": "Demo ruleset: simplified age and income thresholds; official post-matric scholarships depend on student enrollment, social/minority category, and state/central stream rules.",
                "rules": [
                    {"field_name": "age", "operator": "<=", "field_value": "35", "is_mandatory": True, "raw_text": "Age 35 years or under"},
                    {"field_name": "annual_household_income", "operator": "<=", "field_value": "250000", "is_mandatory": True, "raw_text": "Household annual income below ₹2.5 Lakhs"}
                ],
                "documents": [
                    {"document_name": "Income Certificate", "is_mandatory": True, "description": "Authorized tehsildar income certificate"},
                    {"document_name": "Caste Certificate", "is_mandatory": False, "description": "Required for reserved category scholarship streams"},
                    {"document_name": "Aadhaar Card", "is_mandatory": True, "description": "Student identity verification"}
                ]
            },
            {
                "external_scheme_id": "SCH-MGNREGA-005",
                "name": "MGNREGA Rural Employment Guarantee",
                "description": "Guaranteed 100 days of wage employment in a financial year for adult members of rural households.",
                "benefits": "100 days guaranteed wage labor",
                "category": "Employment",
                "government_level": "Central",
                "state": "All India",
                "department": "Ministry of Rural Development",
                "source_url": "https://nrega.nic.in",
                "source_name": "MGNREGA Official Portal",
                "application_url": "https://nrega.nic.in",
                "application_method": "Online",
                "status": "Active",
                "verification_status": "needs_review",
                "is_demo_data": True,
                "last_checked_date": "2026-12-08T00:00:00Z",
                "rule_version": "1.0-demo",
                "trust_note": "Demo ruleset: simplified rural adult residency check; official job card issuance requires Gram Panchayat registration and willingness for unskilled manual work.",
                "rules": [
                    {"field_name": "rural_urban", "operator": "==", "field_value": "Rural", "is_mandatory": True, "raw_text": "Must be resident of a rural area"},
                    {"field_name": "age", "operator": ">=", "field_value": "18", "is_mandatory": True, "raw_text": "Adult age 18 years or above"}
                ],
                "documents": [
                    {"document_name": "Aadhaar Card", "is_mandatory": True, "description": "Job card issue KYC"},
                    {"document_name": "Bank Account", "is_mandatory": True, "description": "Bank account for direct wage deposit"}
                ]
            },
            {
                "external_scheme_id": "SCH-PMAY-006",
                "name": "PM Awas Yojana (PMAY-Urban/Rural)",
                "description": "Financial assistance of up to ₹2.5 Lakhs for construction of pucca house for homeless and low-income families.",
                "benefits": "Up to ₹2.5 Lakhs house subsidy",
                "category": "Housing",
                "government_level": "Central",
                "state": "All India",
                "department": "Ministry of Housing and Urban Affairs",
                "source_url": "https://pmaymis.gov.in",
                "source_name": "PMAY Urban Portal",
                "application_url": "https://pmaymis.gov.in",
                "application_method": "Online",
                "status": "Active",
                "verification_status": "needs_review",
                "is_demo_data": True,
                "last_checked_date": "2026-12-08T00:00:00Z",
                "rule_version": "1.0-demo",
                "trust_note": "Demo ruleset: combines PMAY-U/G with a single ₹6L threshold; official PMAY-U and PMAY-G have distinct EWS/LIG income slabs and SECC housing deprivation criteria.",
                "rules": [
                    {"field_name": "annual_household_income", "operator": "<=", "field_value": "600000", "is_mandatory": True, "raw_text": "Annual household income below ₹6 Lakhs"},
                    {"field_name": "housing_status", "operator": "IN", "field_value": "Rented,Homeless,Other,Kutcha House", "is_mandatory": True, "raw_text": "Family does not own a pucca house in India"}
                ],
                "documents": [
                    {"document_name": "Aadhaar Card", "is_mandatory": True, "description": "Primary applicant & family identity"},
                    {"document_name": "Income Certificate", "is_mandatory": True, "description": "Proof of household annual income"},
                    {"document_name": "Land Document", "is_mandatory": False, "description": "Construction site land title proof"}
                ]
            }
        ]
        for s in schemes:
            s["title"] = s.get("name", "")
            s["benefitAmount"] = s.get("benefits", "")
        return schemes


def get_scheme_provider() -> BaseSchemeProvider:
    """Factory function returning active scheme provider based on environment setting."""
    if (config.SCHEME_PROVIDER or "mock").strip().lower() == "official":
        return OfficialSchemeProvider()
    return MockSchemeProvider()
