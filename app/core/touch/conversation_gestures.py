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


_WORDLESS = re.compile(
    r"\b(?:no words|without (?:saying |using )?(?:a (?:single )?word|words|speaking)|"
    r"wordlessly|silently|don't say (?:anything|a word)|"
    r"(?:show|give|do|try|send) (?:me )?(?:a |your |your best )?(?:silent|wordless))\b",
    re.I,
)


def wants_wordless(text):
    return bool(_WORDLESS.search(unquoted_text(text)))


_CHOICE = re.compile(r"(?:a )?(hug|high five|head pat) or (?:a )?(hug|high five|head pat)"
                     r"(?:\?|[,.!]?) (?:you (?:can )?(?:pick|choose)|your choice)[.!]?")


def gesture_choices(text):
    """Two explicitly offered alternatives. Reactions can never add to these."""
    choice = _CHOICE.fullmatch(" ".join(unquoted_text(text).lower().split()))
    return {name.replace(" ", "_") for name in choice.groups()} if choice else set()


def expression_prompt(messages, text, *, blocked=()):
    """Keep the request next to its output format, outside saved user history."""
    if not messages or messages[-1].get("role") != "user":
        return messages
    content = messages[-1].get("content")
    if not isinstance(content, str) or requests_physical_space(text) or asks_about_gesture(text):
        return messages
    if wants_wordless(text):
        guide = ("For a silent reply, output just [[touch:act::movement]] and stop at ]]. "
                 "Replace movement with 3-8 words showing your answer from a distance "
                 "using your own expression or body language. Begin with a verb. "
                 "Only add dialogue if words are actually needed.")
    elif choices := gesture_choices(text):
        choices.difference_update(blocked)
        if not choices:
            return messages
        tags = " or ".join("[[touch:" + kind + "]]" for kind in sorted(choices))
        guide = (f"If you want to make a gesture they invite, reply with just {tags}. "
                 "The badge shows the action. No narration. Words alone are also fine.")
    elif _INVITE.search(unquoted_text(text)):
        guide = ("If you choose to make the gesture, use its tag. Examples of shortcuts "
                 "are [[touch:hug]], [[touch:high_five]], [[touch:head_pat]]. "
                 "The badge shows your action. No narration.")
    else:
        return messages
    return [*messages[:-1], {**messages[-1], "content": content + "\n\n[Response format] " + guide}]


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
    if previous is None or previous.role != "assistant":
        return ""
    from app.core.touch.gesture_preferences import offer_reply

    answer = offer_reply(text, getattr(previous, "content", ""))
    if answer and answer[1] == "wait":
        return (f"They declined the {answer[0].replace('_', ' ')} you offered. "
                "Let that offer end completely. Follow any new request, or give them room "
                "without proposing a smaller version or a substitute.")
    if answer and answer[1] == "allow":
        return (f"They accepted your offer of a {answer[0].replace('_', ' ')} this once. "
                "If you choose to give it, use its touch tag. No need to ask again. "
                "This says nothing about other gestures or future offers.")
    if not getattr(previous, "gestures", None):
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
        return (f"Last turn you already made this gesture: {kind.replace('_', ' ')}. They just "
                "acknowledged it. The action is complete. Follow their new topic in words. "
                "Leave the gesture and its narration in the previous turn.")
    return (f"Last turn you already made this gesture: {kind.replace('_', ' ')}. "
            "If they have moved on, respond to the new subject in words and leave "
            "the gesture there. A fresh invitation or occasion is yours to respond to.")
