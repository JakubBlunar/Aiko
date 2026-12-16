"""Separate a short new report from the earlier note it might qualify."""
import re

from app.core.infra import timephrase


_ACTION = re.compile(
    r"(?:I|[A-Z][a-z]+) (?:never )?(?:finished|completed|submitted|sent|started|"
    r"cancelled|canceled|postponed|rescheduled) (?:the|my|a|an) [\w '’-]+[.!]?"
)
_CHOICE = re.compile(
    r"I (?:(?:now )?(?:prefer|like) [\w '’-]+|was wrong about [\w -]+, "
    r"I meant [\w -]+)[.!]?"
)


def anchor_update(candidate, rows, session_key, user_name, intentions):
    """Use only the complete new utterance for a single proposed observation.

    An offered plan can bias the generated object even without a proposed edge.
    Don't salvage incomplete citations, invented prose or a rejected basis.
    """
    refs = candidate.get("evidence")
    if (candidate["kind"] not in {"preference", "fact", "event"}
            or candidate.get("basis") != "reported" or candidate.get("destination") != "memory"
            or candidate.get("event_time") or candidate.get("event_time_evidence")
            or candidate.get("observation") or candidate.get("item_context")
            or not isinstance(refs, list) or len(refs) != 1 or not isinstance(refs[0], dict)):
        return candidate
    mid, quote = refs[0].get("message_id"), refs[0].get("quote")
    if (type(mid) is not int or not isinstance(quote, str) or not 8 <= len(quote) <= 240
            or not any(r.id == mid and r.role == "user" and r.session_id == session_key
                       and r.content.strip() == quote for r in rows)
            or timephrase.has_relative_deictic(quote)):
        return candidate
    if candidate["kind"] == "preference":
        if not _CHOICE.fullmatch(quote) or not (
            candidate.get("contextual_relation")
            or re.search(r"\b(?:when|while|during|except|instead|now|meant)\b", quote)
        ):
            return candidate
    elif not ((intentions or candidate.get("follow_through")) and _ACTION.fullmatch(quote)):
        return candidate
    return {**candidate, "content": f"{user_name} said, “{quote}”",
            "supersedes_memory_id": None, "literal_update": True}
