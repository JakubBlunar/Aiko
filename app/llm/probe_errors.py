"""Shared error categories for short Settings model probes."""
import requests


def classify_probe_error(exc: BaseException) -> tuple[str, str]:
    detail = str(exc)[:500] or "Provider rejected the request."
    if isinstance(exc, requests.Timeout):
        return "timeout", "Request timed out."
    if isinstance(exc, requests.ConnectionError):
        return "network", detail
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status in {401, 403}:
        return "unauthorized", detail
    if status == 404:
        return "not_found_model", detail
    if status == 429:
        return "rate_limited", detail

    # raise_for_status() often includes only the URL. Use the bounded body
    # for classification without adding its contents to the displayed error.
    body = response.text[:2000] if isinstance(response, requests.Response) else ""
    text = f"{detail} {body}".lower()
    if "model" in text and "404" in text:
        return "not_found_model", detail
    for code, phrases in (
        ("out_of_memory", ("out of memory", "requires more system memory", "insufficient memory")),
        ("context_length", ("context length", "context_length", "context window",
                            "context_window", "too many tokens", "exceeds the context")),
        ("unauthorized", ("unauthor", "invalid api key", "api_key")),
        ("not_found_model", ("not found",)),
        ("rate_limited", ("rate limit", "quota")),
        ("timeout", ("timed out", "timeout")),
    ):
        if any(phrase in text for phrase in phrases):
            return code, detail
    return "unknown", detail
