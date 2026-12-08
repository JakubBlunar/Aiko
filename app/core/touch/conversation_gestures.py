"""Ground the touch channel in what this conversation turn actually says and does."""
from __future__ import annotations

import json
import re

from app.core.conversation.implicit_need import unquoted_text


_REQUEST = re.compile(
    r"(?:^|[.!?;]\s*|,\s*please\s+)(?:please\s+)?(?:"
    r"(?:(?:(?:can|could|would) you (?:please )?)?give me|I (?:want|need)) "
    r"(?:some |a little )?physical space\b|"
    r"(?:(?:can|could|would) you (?:please )?)?keep your distance\b(?!\s+from\b)|"
    r"(?:don't|do not) touch me\b(?!\s+(?:with|on|unless|if|when))|"
    r"no (?:physical contact|touching)(?=\s*(?:[.!?,;]|$)|\s+(?:please|for now|right now)\b)"
    r")", re.I,
)
_INVITE = re.compile(
    r"(?:^|[.!?;]\s*)(?:actually[, ]+|on second thought[, ]+)?(?:"
    r"(?:(?:please |you can |can you |could you )?(?:hug me|pat my head|give me a "
    r"(?:hug|high[- ]five|head pat))|(?:can|could) I have (?:a |another )"
    r"(?:hug|high[- ]five|head pat))(?: too| now)?|"
    r"I(?:'d like| want) (?:a |another )(?:hug|high[- ]five|head pat)|high[- ]five\?"
    r")(?=[.!?,]|$)", re.I,
)
_GESTURE = re.compile(r"\b(?:head[- ]pat|pat(?:ting|ted)?|hug(?:ging|ged)?|high[- ]five|"
                      r"cuddl(?:e|ed|ing)|boop(?:ed|ing)?|fist[- ]bump|nudg(?:e|ed|ing))\b", re.I)
_ATTRIBUTION = re.compile(
    r"(?:^|[.!?;]\s*)(?:what did [\w' -]+ do|who(?:'s| is| was| would be| did)? "
    r"[^.!?]{1,100}\b(?:whom|who|giving|receiving|patting|hugging)\b[^.!?]*)\?\s*$", re.I,
)
_GIFT = r" (?:an? |another )?(?:head[- ]pat|hug|high[- ]five|fist[- ]bump|nudge|boop|cuddle)\b"
_SPEAKER_GIVES = re.compile(
    r"\bI (?:imagine |imagined |would |was |could )?(?:giving|gave|give) you" + _GIFT + "|"
    r"\bI (?:imagine |imagined |would |was |could )?(?:patting|patted|pat) your head\b", re.I,
)
_AIKO_GIVES = re.compile(
    r"\b(?:you (?:giving|gave|give)|you (?:would|could) give) me" + _GIFT + "|"
    r"\byou (?:patting|patted|pat) my head\b", re.I,
)


def requests_physical_space(text: str) -> bool:
    text = unquoted_text(text)
    last_request = max((m.start() for m in _REQUEST.finditer(text)), default=-1)
    return last_request >= 0 and not _INVITE.search(text, last_request + 1)


def asks_about_gesture(text: str) -> bool:
    if not _GESTURE.search(text):
        return False
    own_words = unquoted_text(text, replacement=". ")
    return bool(_ATTRIBUTION.search(own_words) and not _INVITE.search(own_words))


def gesture_context(text, previous, name="the speaker"):
    if requests_physical_space(text):
        return ("They explicitly asked for physical space. Stay at your own distance in both "
                "speech and action. Leave touch tags out of this reply.")
    if asks_about_gesture(text):
        direction = ""
        source = unquoted_text(text)
        speaker_gives = _SPEAKER_GIVES.search(source)
        aiko_gives = _AIKO_GIVES.search(source)
        if speaker_gives and not aiko_gives:
            direction = (f" Giver: {name}. Recipient: you, Aiko. From your perspective "
                         "the direction is 'you to me'.")
        elif aiko_gives and not speaker_gives:
            direction = (f" Giver: you, Aiko. Recipient: {name}. From your perspective "
                         "the direction is 'me to you'.")
        return ("They asked who did what." + direction + " Answer their question in a single "
                "sentence naming the two roles. Use the conditional for an imagined scene.")
    if previous is None or previous.role != "assistant" or not getattr(previous, "gestures", None):
        return ""
    try:
        rows = json.loads(previous.gestures)
    except (ValueError, TypeError):
        return ""
    if not isinstance(rows, list) or not rows:
        return ""
    entry = rows[0]
    kind = entry.get("kind") if isinstance(entry, dict) else entry
    if not isinstance(kind, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", kind):
        return ""
    if re.match(r"^(?:thanks|thank you)\b", text.strip(), re.I) and not _INVITE.search(text):
        return (f"Last turn you already gave them a {kind.replace('_', ' ')}. They just "
                "acknowledged it. Let that action be finished and follow the rest of their "
                "message. A warm spoken reply is enough here.")
    return (f"Last turn you already gave them a {kind.replace('_', ' ')}. That gesture "
            "landed. If they have moved on, respond to the new subject in words and leave "
            "the gesture there. A fresh invitation or occasion is yours to respond to.")
