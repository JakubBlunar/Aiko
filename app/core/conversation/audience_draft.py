"""A plain-text draft for another audience gets only the material intended for it."""
import re
import sqlite3

from app.core.session.prompt_support import PromptTelemetry, _MESSAGE_OVERHEAD, _SAFETY_TOKENS
from app.llm.token_utils import estimate_tokens


_COMPOSE = re.compile(
    r"(?:(?:can|could|would) you |please )?(?:write|draft|compose|suggest|make) "
    r"(?:me )?(?:a |an |the |some )?(?P<body>.+)", re.I | re.S)
_PUBLIC = re.compile(
    r"\b(?:public(?:ly)?|share (?:with|on)|post (?:on|to)|for (?:my |our )?"
    r"(?:friends|followers|audience|newsletter|blog|website|profile|feed))\b", re.I)
_COPY = re.compile(r"^[\w ’'-]{0,60}\b(?:caption|blurb|post|announcement|bio|description)s?\b",
                   re.I)
_BRIEF = (
    "Write only the requested text for the stated audience. Use the supplied brief "
    "alone. Keep it natural. Avoid personal history, invented facts or experiences, "
    "private asides, stage directions and tags. If essential information is missing, "
    "ask the writer what they want to include. A title alone supports a short "
    "invitation to discover it. Preserve its wording. Add no claims about the "
    "work, contents or setting, no hashtags. This is a draft only."
)


_NOTE = re.compile(
    r"(?:(?:quick|little|short|brief|friendly|casual|thank[- ]you) )?"
    r"(?:note|letter|message|email|text|card) (?:to|for) (?P<name>[\w'’-]{2,36})\b", re.I)
_CONDITIONAL = re.compile(
    r"(?<=[.!?])\s+(?:you (?:can|may) )?(?:mention|include|refer to) "
    r"(?:the |my |our )?(?:present|gift|surprise) (?:only )?if "
    r"(?P<who>[\w’'-]+) (?:already )?knows?(?: about it)?[.!]?(?=\s*$|\s+Just )", re.I)


def recipient_knows(rows, name):
    """Only an unambiguous original purchase and a closely linked reveal count."""
    from app.core.conversation.perspective_sources import near

    person = re.escape(name)
    bought = re.compile(
        r"I (?:bought|made|got|picked out) (?:an?|the) (?P<gift>[\w -]{2,40}) for "
        + person + r"[.!] It['’]s a surprise[.!]?", re.I)
    opened = re.compile(
        r"I gave it to " + person + r" and (?:they|he|she|" + person
        + r") (?:opened|unwrapped|saw) it[.!]?", re.I)
    purchases = [(i, match) for i, row in enumerate(rows)
                 if row["role"] == "user" and (match := bought.fullmatch(row["content"].strip()))]
    if len(purchases) != 1:
        return ""
    index, match = purchases[0]
    for row in rows[index+1:index+3]:
        if not near(rows[index], row) or row["message_id"] > rows[index]["message_id"] + 2:
            break
        if row["role"] == "assistant" and "?" in row["content"]:
            break
        if row["role"] == "user":
            # Do not resolve an intervening object or bypass a correction.
            if not opened.fullmatch(row["content"].strip()):
                return ""
            if any(r["role"] == "user" and r["message_id"] > row["message_id"]
                   and (name.casefold() in r["content"].casefold()
                        or re.search(r"\b(?:actually|correction|mistake|wrong|gift|present|"
                                     r"surprise|opened)\b", r["content"], re.I))
                   for r in rows[index+1:]):
                return ""
            return match["gift"]
    return ""


def note_brief(text, name, db, owner, key, current_id):
    from app.core.conversation.perspective_sources import remarks

    permission = _CONDITIONAL.search(text)
    if not permission:
        return text
    # Leave the conditional topic itself out of the brief if it could spoil the news.
    clean = _CONDITIONAL.sub("", text)
    if permission["who"].casefold() not in (
            "they", "he", "she", name.casefold()):
        return clean
    if db is None or not key or not owner or not hasattr(db, "messages_in_range"):
        return clean
    try:
        rows = remarks(db, owner, key, current_id)
    except sqlite3.Error:
        return clean
    item = recipient_knows(rows, name)
    if item:
        return (clean + f"\nOptional detail: {name} already received the {item}. "
                "Leave their reaction open.")
    return clean


def brief(text, db=None, owner="", key="", current_id=None):
    if not text:
        return None
    match = _COMPOSE.fullmatch(text.strip())
    if not match:
        return None
    body = match["body"]
    if _COPY.match(body) and _PUBLIC.search(body):
        return text.strip()
    if note := _NOTE.match(body):
        return note_brief(text.strip(), note["name"], db, owner, key, current_id)
    return None


def draft_prompt(request, context_window, response_budget):
    """No personal prompt, retrieval, actions or pending cues in a standalone draft."""
    messages = [{"role": "system", "content": _BRIEF}, {"role": "user", "content": request}]
    system = estimate_tokens(_BRIEF) + _MESSAGE_OVERHEAD
    user = estimate_tokens(request) + _MESSAGE_OVERHEAD
    budget = max(0, context_window - response_budget - _SAFETY_TOKENS)
    if system + user > budget:
        request = "Ask for a shorter brief without including any private context."
        messages[-1]["content"] = request
        user = estimate_tokens(request) + _MESSAGE_OVERHEAD
    return messages, PromptTelemetry(
        context_window=context_window, budget_tokens=budget, system_tokens=system,
        user_tokens=user, system_prompt=_BRIEF, prompt_tokens_estimate=system + user,
        practical_reply_kind="audience_draft")
