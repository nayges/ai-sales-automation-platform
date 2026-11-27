"""Unit tests: normalisation and validation of raw lead rows."""
from app.services.validation import clean_text, normalize_row


def codes(lead):
    return {(i["field"], i["code"]) for i in lead.issues}


def test_valid_row_is_normalised():
    n = normalize_row({"Email": "  Pat.Lee@Quillon-Labs.Example ", "first_name": "Pat", "industry": "SaaS", "employees": "1,200",
                       "country": "ca", "demo_requested": "Yes", "consent": "opt-in"})
    assert n.valid and n.email == "pat.lee@quillon-labs.example"
    assert n.domain == "quillon-labs.example" and n.industry == "software" and n.employees == 1200
    assert n.country == "CA" and n.demo_requested is True and n.consent == "granted"


def test_missing_email_is_error():
    n = normalize_row({"first_name": "No", "last_name": "Email"})
    assert not n.valid and ("email", "missing") in codes(n)


def test_invalid_email_formats():
    for bad in ("not-an-email", "a@@b.example", "a@b", "a b@c.example", "x@-bad.example"):
        n = normalize_row({"email": bad})
        assert not n.valid and n.email is None, bad


def test_missing_fields_are_reported_not_fatal():
    n = normalize_row({"email": "a@b.example"})
    assert n.valid
    info = [i for i in n.issues if i["code"] == "missing_fields"][0]
    assert "industry" in info["message"] and "employees" in info["message"] and info["severity"] == "info"


def test_bad_numbers_and_booleans_become_warnings():
    n = normalize_row({"email": "a@b.example", "employees": "-5", "pages_visited": "lots", "demo_requested": "maybe", "consent": "perhaps", "country": "Canada"})
    c = codes(n)
    assert n.valid and n.employees is None and n.pages_visited == 0 and n.demo_requested is False and n.consent == "unknown"
    assert {("employees", "invalid_number"), ("pages_visited", "invalid_number"), ("demo_requested", "invalid_boolean"),
            ("consent", "invalid_value"), ("country", "invalid_format")} <= c


def test_free_email_domain_not_used_as_company():
    n = normalize_row({"email": "someone@gmail.com"})
    assert n.domain is None and ("email", "free_email_domain") in codes(n)


def test_unknown_industry_maps_to_other():
    n = normalize_row({"email": "a@b.example", "industry": "Space mining"})
    assert n.industry == "other" and ("industry", "unrecognized") in codes(n)


def test_control_chars_stripped_and_lengths_bounded():
    assert clean_text("a\x00b\x1bc  d") == "abc d"
    n = normalize_row({"email": "a@b.example", "first_name": "x" * 500, "interest": "y" * 5000})
    assert len(n.first_name) == 100 and len(n.interest_text) == 2000
    assert ("first_name", "truncated") in codes(n) and ("interest", "truncated") in codes(n)


def test_domain_cleanup_and_company_fallback():
    n = normalize_row({"email": "a@other.example", "domain": "https://www.Fennick-Works.example/about"})
    assert n.domain == "fennick-works.example" and n.company == "Fennick Works"
    n2 = normalize_row({"email": "a@b.example", "domain": "bad domain!"})
    assert ("domain", "invalid_format") in codes(n2) and n2.domain == "b.example"


def test_consent_values():
    assert normalize_row({"email": "a@b.example", "consent": "no"}).consent == "withdrawn"
    assert normalize_row({"email": "a@b.example", "consent": ""}).consent == "unknown"
    assert normalize_row({"email": "a@b.example", "consent": True}).consent == "granted"
