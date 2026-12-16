"""A plain-text draft for another audience gets only the material intended for it."""
import re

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


def brief(text):
    if not text:
        return None
    match = _COMPOSE.fullmatch(text.strip())
    if not match:
        return None
    body = match["body"]
    if _COPY.match(body) and _PUBLIC.search(body):
        return text.strip()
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
