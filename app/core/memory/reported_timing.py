"""Resolve timing on a cited first-person plan without assuming completion."""
import re

from app.core.infra import timephrase
from app.core.memory.promise_evidence import supported_deadline

_PLAN = re.compile(
    r"(?P<body>I(?:['’]m| am) [a-z]+ing [\w ’'-]{2,100}) (?P<time>tomorrow|later)[.!]?", re.I)
_MIXED = re.compile(
    r"I [\w ’'-]{2,100} today[.!] (?P<taste>I (?:generally|usually|always) "
    r"(?:prefer|love|like|enjoy) [\w ’'-]{2,100}[.!]?)", re.I)
_QUALIFIED = re.compile(
    r"\b(?:not|if|unless|maybe|except|never|might|could|only|thinking|wondering|"
    r"considering|hoping|trying|planning|assuming|guessing|apparently|probably|"
    r"feeling|expecting|predicting|worried|wish\w*|dreaming|pretending|"
    r"imagining|delaying|avoiding|cancelling|canceling|postponing|instead|until)\b", re.I)


def plan_day(text, stamp):
    """The source clock anchors relative days. A vague reference supplies no date."""
    if not isinstance(text, str) or len(text) > 160:
        return None
    match = _PLAN.fullmatch(text.strip())
    if not match or _QUALIFIED.search(text) or timephrase.has_relative_deictic(match["body"]):
        return None
    if match["time"].lower() == "later":
        return match, None
    when, precision = supported_deadline(match["time"], text, timephrase.parse_iso(stamp))
    if when and precision == "day":
        return match, when.date()
    return None


def plan_context(text, stamp):
    result = plan_day(text, stamp)
    if not result:
        return None
    _, day = result
    timing = (f"Planned for {day:%A %Y-%m-%d}." if day else
              "No date given. 'Later' could even mean another day.")
    return timing + " From this alone I can't tell whether it happened either way."


def anchored_note(candidate, rows, session_key, user_name):
    """Replace only a matching single citation with the speaker's own supported words."""
    evidence = candidate.get("evidence")
    if (candidate.get("kind") not in {"event", "fact", "preference"}
            or candidate.get("destination", "memory") != "memory"
            or candidate.get("basis", "reported") not in ("reported", "stated plan")
            or not isinstance(evidence, list) or len(evidence) != 1
            or not isinstance(evidence[0], dict) or type(evidence[0].get("message_id")) is not int
            or any(candidate.get(key) is not None for key in (
                "supersedes_memory_id", "contextual_relation", "follow_through",
                "observation", "item_context"))):
        return candidate
    item = evidence[0]
    row = next((r for r in rows if r.session_id == session_key and r.role == "user"
                and r.id == item["message_id"]), None)
    if not row:
        return candidate
    source = row.content.strip()
    quote = item.get("quote")
    if not isinstance(quote, str) or not quote or quote not in source:
        return candidate
    content = str(candidate.get("content") or "")
    taste = _MIXED.fullmatch(source)
    if (taste and candidate.get("basis", "reported") == "reported"
            and taste["taste"].rstrip(".!") in quote
            and re.search(r"\b(?:prefer|enjoy|love|like)s?\b", content, re.I)
            and not _QUALIFIED.search(taste["taste"])):
        return dict(kind="preference", temporal_type="preference", basis="reported",
                    content=f'{user_name} said, “{taste["taste"]}”',
                    salience=candidate.get("salience", .5), event_time=None,
                    evidence=[{"message_id": row.id, "quote": taste["taste"]}])
    if quote.rstrip(".!") != source.rstrip(".!"):
        return candidate
    if (candidate.get("kind") == "preference"
            or not re.search(r"\b(?:plans?|intends?|planning|going to|will)\b", content, re.I)):
        return candidate
    resolved = plan_day(source, row.created_at)
    if not resolved:
        return candidate
    match, day = resolved
    label = f"for {day.isoformat()}" if day else "with no date specified"
    return dict(kind="event", temporal_type="future_plan", basis="reported",
                content=f'{user_name} described a plan {label}: “{match["body"]}”.',
                salience=candidate.get("salience", .5), event_time=None, evidence=evidence,
                event_time_evidence={"message_id": row.id, "quote": match["time"]} if day else None)
