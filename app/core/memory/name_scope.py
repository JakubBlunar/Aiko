"""Keep a shared first name from silently joining two descriptions."""
import re

from app.core.infra import timephrase

_NAME = r"[A-Z][^\W\d_]{1,34}(?:[-’'][A-Z][^\W\d_]+)?"
_LABEL = re.compile(rf"^(?:My|my) (?P<role>[a-z][a-z-]{{1,32}}) (?P<name>{_NAME}) ")
_REPORT = re.compile(
    rf"(?:(?:My|my) (?P<role>[a-z][a-z-]{{1,32}}) )?(?P<name>{_NAME}) "
    r"(?P<event>[a-z][\w'’ -]{3,145})[.!]?")


def name_report(text):
    return _REPORT.fullmatch(text.strip()) if len(text) <= 210 else None


def descriptions(name, accounts):
    roles = set()
    for line in accounts:
        label = _LABEL.match(line.strip())
        if label and label["name"] == name:
            roles.add(label["role"])
    return roles


def preserve_name_report(source, quote, rows, candidate):
    """Retain the supported report as spoken, including an omitted role."""
    report = name_report(source.content)
    if (not report or report["name"] not in quote or timephrase.has_relative_deictic(source.content)
            or candidate.get("temporal_type") in {"future_plan", "preference"}
            or any(candidate.get(k) is not None for k in (
                "supersedes_memory_id", "contextual_relation", "follow_through",
                "observation", "event_time", "event_time_evidence"))):
        return False
    accounts = (r.content for r in rows
                if r.session_id == source.session_id and r.role == "user")
    return len(descriptions(report["name"], accounts)) > 1


def separate_reports(citations, rows, session_key, candidate):
    """Do not fuse multiple accounts on a shared name alone."""
    by_id = {r.id: r for r in rows if r.session_id == session_key and r.role == "user"}
    name = None
    for citation in citations:
        row = by_id.get(citation["message_id"])
        if not row or not preserve_name_report(row, citation["quote"], rows, candidate):
            return citations
        current = name_report(row.content)["name"]
        if name is not None and current != name:
            return citations
        name = current
    # Keep one literal source. A pair of valid citations needn't
    # establish continuity between the two descriptions.
    return [max(citations, key=lambda citation: citation["message_id"])]
