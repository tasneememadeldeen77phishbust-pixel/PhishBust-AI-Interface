"""Public Python functions for PhishBust v2 email text analysis."""

from threading import Lock

import joblib

from email_dom import METADATA_FIELDS, TEXT_FIELDS, empty_data, extract_email_data
from predict import analysis_failure, analyze_email, latest_model, prepare_email_text

__all__ = ["extract_email_data", "analyze_text", "analyze_email_dom", "analyze_email_data"]

_model_lock = Lock()
_bundle = None


def analyze_text(subject: str, body: str) -> dict:
    """Apply the calibrated model and three-outcome decision policy."""
    if not isinstance(subject, str) or not isinstance(body, str):
        return analysis_failure("invalid_text_input")
    if not prepare_email_text(subject, body):
        return analysis_failure("missing_email_text")

    global _bundle
    with _model_lock:
        if _bundle is None:
            try:
                _bundle = joblib.load(latest_model())
            except Exception:
                return analysis_failure("model_load_failed")
        bundle = _bundle
    return analyze_email(bundle, subject, body)


def _result(data, text, warnings=()):
    errors = [text["reason"]] if text["status"] == "analysis_failed" else []
    return {
        "status": text["classification"],
        "risk_score": text["risk_score"],
        "analysis_scope": "EMAIL_TEXT_ONLY",
        "extracted_data": data,
        "analysis": {
            "text": text,
            "sender": {"status": "NOT_ANALYZED", "risk_score": None},
            "urls": {"status": "NOT_ANALYZED", "risk_score": None},
        },
        "warnings": list(warnings),
        "errors": errors,
    }


def analyze_email_data(email_data: dict) -> dict:
    """Validate a plain-text email dictionary and return a structured result."""
    if not isinstance(email_data, dict):
        return _result(empty_data("could_not_extract"), analysis_failure("invalid_email_data"))

    data = empty_data()
    statuses = data["field_status"]
    warnings = []
    for name in (*TEXT_FIELDS, *METADATA_FIELDS):
        value = email_data.get(name)
        if isinstance(value, str) and value.strip():
            data[name] = value
            statuses[name] = "available"
        elif value is not None and not isinstance(value, str):
            statuses[name] = "could_not_extract"
            if name in METADATA_FIELDS:
                warnings.append(f"invalid_{name}")

    urls = email_data.get("urls")
    links = email_data.get("links")
    if isinstance(urls, list) and all(isinstance(url, str) and url.strip() for url in urls):
        data["urls"] = list(dict.fromkeys(urls))
    elif urls is not None:
        statuses["urls"] = "could_not_extract"
        warnings.append("invalid_urls")
    if isinstance(links, list) and all(
        isinstance(link, dict)
        and isinstance(link.get("href"), str) and link["href"].strip()
        and isinstance(link.get("text"), str)
        for link in links
    ):
        data["links"] = [{"href": link["href"], "text": link["text"]} for link in links]
        data["urls"] = list(dict.fromkeys([*data["urls"], *(link["href"] for link in data["links"])]))
    elif links is not None:
        statuses["links"] = "could_not_extract"
        warnings.append("invalid_links")
    for name in ("urls", "links"):
        if data[name]:
            statuses[name] = "available"

    supplied_status = email_data.get("field_status")
    if isinstance(supplied_status, dict):
        for name, status in statuses.items():
            if status == "missing" and supplied_status.get(name) == "could_not_extract":
                statuses[name] = "could_not_extract"

    if any(statuses[name] == "could_not_extract" for name in TEXT_FIELDS):
        return _result(data, analysis_failure("invalid_or_unextractable_email_text"), warnings)
    return _result(data, analyze_text(data["subject"], data["body"]), warnings)


def analyze_email_dom(dom_html: str) -> dict:
    """Extract and analyze one email HTML fragment."""
    if not isinstance(dom_html, str):
        return _result(empty_data("could_not_extract"), analysis_failure("invalid_html_input"))
    return analyze_email_data(extract_email_data(dom_html))
