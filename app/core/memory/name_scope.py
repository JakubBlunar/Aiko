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


def news_reminder(rows):
    if any(row.role == "user" and (report := name_report(row.content))
           and report["role"] and re.match(r"(?:\w+ed|won|got|made|began|took|lost|bought)\b",
                                           report["event"]) for row in rows):
        return ("A personal update about someone they know can matter later. Keep the "
                "person's description with the event in one reported event note if useful. "
                "Cite the complete user line. A shared first name supplies no other details.")
    return ""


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


def stated_news(candidate, rows, session_key, user_name):
    """A mislabeled proposal can yield only the complete first-hand update."""
    items = candidate.get("evidence")
    if (candidate.get("basis") != "stated" or candidate.get("kind") != "event"
            or candidate.get("temporal_type") != "past_event"
            or candidate.get("destination", "memory") != "memory"
            or not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict)
            or type(items[0].get("message_id")) is not int):
        return candidate
    row = next((r for r in rows if r.id == items[0]["message_id"] and r.session_id == session_key
                and r.role == "user"), None)
    if (not row or row.content != items[0].get("quote")
            or not preserve_name_report(row, row.content, rows, candidate)):
        return candidate
    return dict(content=f'{user_name} said, “{row.content}”', kind="event",
                temporal_type="past_event", basis="reported", evidence=items,
                salience=candidate.get("salience", .5))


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
