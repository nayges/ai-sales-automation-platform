"""Normalisation and validation of raw lead rows (CSV or webhook). Pure functions, no I/O.

Every inbound value is treated as untrusted: control characters are stripped, lengths are bounded,
and free text is never interpreted as instructions anywhere in the system.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

EMAIL_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
FREE_EMAIL_DOMAINS = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com", "aol.com", "proton.me", "protonmail.com", "gmx.com"}

INDUSTRIES = {
    "software": "software", "saas": "software", "technology": "software", "tech": "software",
    "logistics": "logistics", "transportation": "logistics", "supply chain": "logistics",
    "manufacturing": "manufacturing", "industrial": "manufacturing",
    "financial services": "financial_services", "financial_services": "financial_services", "fintech": "financial_services", "finance": "financial_services",
    "professional services": "professional_services", "professional_services": "professional_services", "consulting": "professional_services",
    "retail": "retail", "ecommerce": "retail", "e-commerce": "retail",
    "healthcare": "healthcare", "education": "education", "nonprofit": "nonprofit", "government": "government",
}
TRUE_VALUES = {"yes", "y", "true", "1", "granted", "opt-in", "opt_in", "optin"}
FALSE_VALUES = {"no", "n", "false", "0", "withdrawn", "opt-out", "opt_out", "unsubscribed"}

FIELD_LIMITS = {"first_name": 100, "last_name": 100, "title": 150, "company": 200, "external_ref": 64}
RECOMMENDED_FIELDS = ("first_name", "last_name", "title", "company", "industry", "employees", "country")
MAX_INTEREST_CHARS = 2000


def clean_text(value: object, limit: int | None = None) -> str | None:
    """Strip control characters and surrounding whitespace; empty -> None."""
    if value is None:
        return None
    text = str(value)
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        return None
    return text[:limit] if limit else text


def normalize_email(value: object) -> str | None:
    text = clean_text(value)
    return text.lower() if text else None


@dataclass
class NormalizedLead:
    email: str | None
    first_name: str | None = None
    last_name: str | None = None
    title: str | None = None
    company: str | None = None
    domain: str | None = None
    industry: str | None = None
    employees: int | None = None
    country: str | None = None
    interest_text: str | None = None
    pages_visited: int = 0
    demo_requested: bool = False
    consent: str = "unknown"  # granted | withdrawn | unknown
    external_ref: str | None = None
    issues: list[dict] = field(default_factory=list)
    valid: bool = True

    def issue(self, field_name: str, code: str, message: str, severity: str = "warning") -> None:
        self.issues.append({"field": field_name, "code": code, "message": message, "severity": severity})
        if severity == "error":
            self.valid = False

    @property
    def dedupe_name_key(self) -> tuple[str, str] | None:
        if self.first_name and self.last_name and self.domain:
            return (f"{self.first_name} {self.last_name}".lower(), self.domain)
        return None


def _parse_int(value: object) -> int | None:
    text = clean_text(value)
    if text is None:
        return None
    text = text.replace(",", "").replace("_", "")
    if not re.fullmatch(r"\d{1,9}", text):
        raise ValueError(text)
    return int(text)


def _parse_bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    text = clean_text(value)
    if text is None:
        return None
    t = text.lower()
    if t in TRUE_VALUES:
        return True
    if t in FALSE_VALUES:
        return False
    raise ValueError(text)


def normalize_row(raw: dict) -> NormalizedLead:
    """Validate one raw row. Never raises: problems are returned as structured issues."""
    row = {str(k).strip().lower(): v for k, v in (raw or {}).items() if k is not None}
    lead = NormalizedLead(email=normalize_email(row.get("email")))

    if lead.email is None:
        lead.issue("email", "missing", "Email is required to contact or deduplicate a lead", "error")
    elif len(lead.email) > 254 or not EMAIL_RE.match(lead.email):
        lead.issue("email", "invalid_format", "Email address is not valid", "error")
        lead.email = None

    for name, limit in FIELD_LIMITS.items():
        value = clean_text(row.get(name))
        if value and len(value) > limit:
            lead.issue(name, "truncated", f"{name} truncated to {limit} characters")
            value = value[:limit]
        setattr(lead, name, value)

    domain = clean_text(row.get("domain"))
    if domain:
        domain = domain.lower().removeprefix("http://").removeprefix("https://").removeprefix("www.").split("/")[0]
        if not DOMAIN_RE.match(domain):
            lead.issue("domain", "invalid_format", "Company domain is not valid; ignored")
            domain = None
    if not domain and lead.email:
        email_domain = lead.email.split("@", 1)[1]
        if email_domain not in FREE_EMAIL_DOMAINS:
            domain = email_domain
    lead.domain = domain
    if lead.email and lead.email.split("@", 1)[1] in FREE_EMAIL_DOMAINS:
        lead.issue("email", "free_email_domain", "Free email provider: company fit cannot be confirmed from the domain")

    industry = clean_text(row.get("industry"))
    if industry:
        slug = INDUSTRIES.get(industry.lower())
        if slug is None:
            lead.issue("industry", "unrecognized", f"Unrecognized industry '{industry[:40]}' recorded as 'other'")
            slug = "other"
        lead.industry = slug

    try:
        lead.employees = _parse_int(row.get("employees"))
    except ValueError:
        lead.issue("employees", "invalid_number", "Employee count must be a whole non-negative number; ignored")

    country = clean_text(row.get("country"))
    if country:
        if re.fullmatch(r"[A-Za-z]{2}", country):
            lead.country = country.upper()
        else:
            lead.issue("country", "invalid_format", "Country must be an ISO 3166-1 alpha-2 code; ignored")

    interest = clean_text(row.get("interest") if row.get("interest") is not None else row.get("interest_text"))
    if interest and len(interest) > MAX_INTEREST_CHARS:
        lead.issue("interest", "truncated", f"Interest text truncated to {MAX_INTEREST_CHARS} characters")
        interest = interest[:MAX_INTEREST_CHARS]
    lead.interest_text = interest

    try:
        pages = _parse_int(row.get("pages_visited"))
        lead.pages_visited = min(pages or 0, 10_000)
    except ValueError:
        lead.issue("pages_visited", "invalid_number", "pages_visited must be a whole number; treated as 0")
    try:
        lead.demo_requested = bool(_parse_bool(row.get("demo_requested")))
    except ValueError:
        lead.issue("demo_requested", "invalid_boolean", "demo_requested must be yes/no; treated as no")
    try:
        consent = _parse_bool(row.get("consent"))
        lead.consent = "unknown" if consent is None else ("granted" if consent else "withdrawn")
    except ValueError:
        lead.issue("consent", "invalid_value", "Consent value not understood; recorded as unknown (no outreach)")

    if lead.company is None and lead.domain:
        lead.company = lead.domain.split(".")[0].replace("-", " ").title()

    missing = [f for f in RECOMMENDED_FIELDS if getattr(lead, f) in (None, "")]
    if missing:
        lead.issue("record", "missing_fields", "Missing fields: " + ", ".join(missing), "info")
    return lead
