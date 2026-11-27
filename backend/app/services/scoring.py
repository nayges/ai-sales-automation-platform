"""Explainable, deterministic lead scoring: company fit (0-60) + expressed interest (0-40).

Every point awarded is returned as a component with the rule that produced it, so a reviewer can
see exactly why a lead ranks where it does. Interest text is matched against a fixed keyword list
only; it is never executed, templated or sent to a model by the scorer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MODEL_VERSION = "rules-v1.0"
FIT_MAX = 60
INTEREST_MAX = 40
TIER_A_MIN = 65
TIER_B_MIN = 40

INDUSTRY_POINTS = {
    "software": 20, "logistics": 20, "manufacturing": 16, "financial_services": 14,
    "professional_services": 12, "retail": 8, "healthcare": 6, "education": 4,
    "nonprofit": 2, "government": 2, "other": 4,
}
TARGET_COUNTRIES = {"CA", "US", "GB"}
SENIORITY_RULES = [
    (re.compile(r"\b(intern|student|trainee)\b", re.I), 0, "Intern/student title"),
    (re.compile(r"\b(ceo|cfo|coo|cto|cio|chief|founder|owner|president|vp|vice president|head)\b", re.I), 15, "Executive / head-of title"),
    (re.compile(r"\bdirector\b", re.I), 13, "Director title"),
    (re.compile(r"\b(manager|lead|principal)\b", re.I), 10, "Manager / lead title"),
]
INTENT_KEYWORDS = [
    (re.compile(r"\bpric(e|es|ing)\b|\bquote\b", re.I), "pricing"),
    (re.compile(r"\b(demo|trial|pilot)\b", re.I), "demo/trial"),
    (re.compile(r"\bintegrat(e|ion|ions)\b|\bapi\b", re.I), "integration"),
    (re.compile(r"\bbudget(ed)?\b", re.I), "budget"),
    (re.compile(r"\b(this|next) (quarter|month)\b|\btimeline\b|\bq[1-4]\b", re.I), "timeline"),
    (re.compile(r"\b(replace|replacing|migrat(e|ing|ion)|switch(ing)?)\b", re.I), "replacing a tool"),
]
NEGATIVE_KEYWORDS = [
    (re.compile(r"\b(just browsing|no budget|not interested|research project|homework)\b", re.I), "low-intent phrase"),
    (re.compile(r"\b(job|career|hiring|internship|resume|cv)\b", re.I), "job-seeking, not buying"),
    (re.compile(r"\b(student|school assignment)\b", re.I), "student enquiry"),
]


@dataclass(frozen=True)
class ScoreResult:
    total: float
    fit_score: float
    interest_score: float
    tier: str
    components: list[dict]
    model_version: str = MODEL_VERSION


def _c(group: str, factor: str, points: float, max_points: float, reason: str) -> dict:
    return {"group": group, "factor": factor, "points": points, "max_points": max_points, "reason": reason}


def tier_for(total: float) -> str:
    return "A" if total >= TIER_A_MIN else "B" if total >= TIER_B_MIN else "C"


def score_lead(*, industry: str | None, employees: int | None, title: str | None, country: str | None,
               email: str | None, demo_requested: bool, pages_visited: int, interest_text: str | None) -> ScoreResult:
    comps: list[dict] = []

    # --- company fit ---------------------------------------------------------------
    if industry:
        pts = INDUSTRY_POINTS.get(industry, 4)
        comps.append(_c("fit", "industry", pts, 20, f"Industry '{industry}' is worth {pts}/20 in the ideal customer profile"))
    else:
        comps.append(_c("fit", "industry", 0, 20, "Industry missing: no fit points awarded"))

    if employees is None:
        comps.append(_c("fit", "company_size", 0, 20, "Employee count missing: no size points awarded"))
    elif 50 <= employees <= 1000:
        comps.append(_c("fit", "company_size", 20, 20, f"{employees} employees is inside the 50-1,000 target band"))
    elif 20 <= employees < 50 or 1000 < employees <= 5000:
        comps.append(_c("fit", "company_size", 12, 20, f"{employees} employees is adjacent to the target band"))
    elif employees > 5000:
        comps.append(_c("fit", "company_size", 8, 20, f"{employees} employees: enterprise, longer sales cycle"))
    else:
        comps.append(_c("fit", "company_size", 4, 20, f"{employees} employees is below the 20-employee minimum"))

    if title:
        for rx, pts, label in SENIORITY_RULES:
            if rx.search(title):
                comps.append(_c("fit", "seniority", pts, 15, f"{label} ('{title[:60]}')"))
                break
        else:
            comps.append(_c("fit", "seniority", 4, 15, f"Individual-contributor title ('{title[:60]}')"))
    else:
        comps.append(_c("fit", "seniority", 0, 15, "Job title missing: no seniority points"))

    if country in TARGET_COUNTRIES:
        comps.append(_c("fit", "market", 5, 5, f"Country {country} is a served market"))
    elif country:
        comps.append(_c("fit", "market", 2, 5, f"Country {country} is outside the primary markets"))
    else:
        comps.append(_c("fit", "market", 0, 5, "Country missing"))

    if email and email.split("@", 1)[-1] in {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com", "aol.com", "proton.me", "protonmail.com", "gmx.com"}:
        comps.append(_c("fit", "business_email", -5, 0, "Free email provider: company identity unverified (-5)"))

    fit = max(0.0, min(FIT_MAX, sum(c["points"] for c in comps if c["group"] == "fit")))

    # --- expressed interest --------------------------------------------------------
    if demo_requested:
        comps.append(_c("interest", "demo_request", 15, 15, "Requested a demo"))
    else:
        comps.append(_c("interest", "demo_request", 0, 15, "No demo request"))
    pages = max(0, min(int(pages_visited or 0), 10))
    comps.append(_c("interest", "engagement", pages, 10, f"{int(pages_visited or 0)} pages visited (1 point each, max 10)"))

    text = interest_text or ""
    hits = [label for rx, label in INTENT_KEYWORDS if rx.search(text)]
    kw_pts = min(15, 3 * len(hits))
    comps.append(_c("interest", "stated_intent", kw_pts, 15,
                    ("Intent signals in message: " + ", ".join(hits)) if hits else "No buying-intent keywords in message"))
    for rx, label in NEGATIVE_KEYWORDS:
        if rx.search(text):
            comps.append(_c("interest", "negative_signal", -5, 0, f"Message suggests {label} (-5)"))
    interest = max(0.0, min(INTEREST_MAX, sum(c["points"] for c in comps if c["group"] == "interest")))

    total = round(fit + interest, 1)
    return ScoreResult(total=total, fit_score=round(fit, 1), interest_score=round(interest, 1), tier=tier_for(total), components=comps)


def model_description() -> dict:
    return {
        "model_version": MODEL_VERSION,
        "type": "deterministic rules (no machine learning, no AI model)",
        "fit_max": FIT_MAX, "interest_max": INTEREST_MAX,
        "tiers": {"A": f">= {TIER_A_MIN}", "B": f"{TIER_B_MIN}-{TIER_A_MIN - 0.1}", "C": f"< {TIER_B_MIN}"},
        "industry_points": INDUSTRY_POINTS,
        "company_size": {"50-1000": 20, "20-49 or 1001-5000": 12, ">5000": 8, "<20": 4, "missing": 0},
        "seniority": {"executive/head": 15, "director": 13, "manager/lead": 10, "individual contributor": 4, "intern/student": 0},
        "market": {"CA/US/GB": 5, "other": 2, "missing": 0},
        "penalties": {"free email domain": -5, "each negative phrase group": -5},
        "interest": {"demo request": 15, "pages visited": "1 per page, max 10", "intent keyword groups": "3 each, max 15"},
        "intent_keyword_groups": [label for _, label in INTENT_KEYWORDS],
    }
