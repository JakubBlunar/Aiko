"""Recognize a bounded, single activity request whose full wording can be retained."""
import re

from app.core.infra import timephrase


CHANGE = re.compile(r"\b(?:instead|no longer|changed my mind|changed preference)\b", re.I)
_REQUEST = re.compile(
    r"(?:for|during|while|when) ([a-z][a-z -]{1,55}),\s*"
    r"(?:please |I (?:prefer|want|would like) (?:you to|it when you) )([^.!?;]+)[.!]?", re.I,
)
_COMPLEX = re.compile(
    r"\b(?:except|unless|until|if|instead of|before|after|once|this|next|last|only on)\b|\d", re.I,
)


def request_activity(quote):
    if len(quote) > 160 or _COMPLEX.search(quote) or timephrase.has_relative_deictic(quote):
        return None
    match = _REQUEST.fullmatch(quote)
    if not match or re.search(r"\b(?:when|while|during|whenever|only|provided|from|"
                              r"on (?:week\w*|\w+days?))\b", match[2], re.I):
        return None
    return match[1].lower().strip()


def original_change_wording(candidate, rows, session_key):
    """Keep earlier details out of a paraphrase when the whole changed request is available."""
    cited = candidate.get("evidence")
    if (candidate.get("kind") != "preference" or candidate.get("basis") != "reported"
            or not isinstance(cited, list) or len(cited) != 1 or not isinstance(cited[0], dict)):
        return None
    quote = cited[0].get("quote")
    if not isinstance(quote, str) or not CHANGE.search(quote) or not request_activity(quote):
        return None
    if any(row.id == cited[0].get("message_id") and row.role == "user"
           and row.session_id == session_key and row.content == quote for row in rows):
        return quote
    return None
