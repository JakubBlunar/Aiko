"""Answer narrow questions about recorded feedback using current message rows."""

from __future__ import annotations

import re

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.relationship.reaction_targets import counts, gesture_label, reference
from app.core.relationship.user_reactions import REACTION_KINDS

_WHICH = r"(?:which|what) (?:one|bit|part|line|joke|message|reply|bubble|response)"
_KINDS = "|".join((*REACTION_KINDS, "eye roll", "thumbs up", "laughing"))
_LOOKUP = re.compile(
    rf"(?:{_WHICH} (?:got|had|has) my (?P<kind>{_KINDS})(?: reaction)?|"
    rf"(?:{_WHICH}|what) did i (?:react to with|put|leave|give|tap) "
    rf"(?:(?:a|an|my) )?(?P<other>{_KINDS})(?: reaction)?(?: on| to)?|"
    rf"(?:{_WHICH}|what) did i (?P<verb>heart|laugh at|react to)|"
    rf"{_WHICH} i (?P<past>hearted|laughed at|reacted to)|"
    rf"{_WHICH} (?P<indirect>made me laugh))"
)
_RETURN = re.compile(r"did i ([a-z]+)(?: you)? back")
_NAMES = {"thumbs": "thumbs up", "eyeroll": "eye roll"}
_ALIASES = {"laugh at": "laugh", "laughing": "laugh", "made me laugh": "laugh",
            "eye roll": "eyeroll", "thumbs up": "thumbs", "react to": "",
            "hearted": "heart", "laughed at": "laugh", "reacted to": ""}


def _answer(reply):
    return PracticalAnswer("Use only the reaction recorded on the whole reply. " + reply, reply)


def reaction_answer(db, key, text, history):
    question = " ".join((text or "").lower().split()).rstrip("?.!")
    question = re.sub(r"^(?:do you remember|can you tell me|remind me,?) ", "", question)
    returned = _RETURN.fullmatch(question)
    if returned and history and history[-1].role == "assistant":
        # A question immediately after a gesture. A button can establish a
        # response in chat, but cannot establish a matching physical action.
        row = db.get_message_row(history[-1].id)
        if (row and row.session_id == key and row.role == "assistant" and counts(row)
                and len(returned[1]) >= 3
                and re.search(r"\b" + returned[1] + r"(?:s|d|ed)?\b", gesture_label(row), re.I)):
            return _answer("I saw your reaction to my message. I can't tell from that alone "
                           "whether you did it back.")
        return None

    match = _LOOKUP.fullmatch(question)
    if not match:
        return None
    requested = next(part for part in match.groups() if part)
    kind = _ALIASES.get(requested, requested)
    implied = requested in {"made me laugh", "laugh at", "laughed at"}
    # A general laugh question may be about a story. Never displace it
    # with a click from outside the recent conversation.
    recent = {r.id for r in history[-12:] if r.role == "assistant"} if implied else set()
    matches = []
    for row in db.reacted_replies(key):
        if implied and row.id not in recent:
            continue
        saved = counts(row)
        if not saved or (kind and not saved.get(kind)):
            continue
        target = reference(row, speaker="my")
        if target:
            matches.append(target)
        if len(matches) == 2:
            break

    if not matches and implied:
        # They may have *told* us what made them laugh without using a button.
        return None
    label = _NAMES.get(kind, kind)
    feedback = f"{label} reaction" if label else "reaction"
    if not matches:
        return _answer(f"I don't see that {feedback} on the recent replies I can check here.")
    if len(matches) > 1:
        return _answer(f"I see that on more than one reply, including {matches[0]} "
                       f"and {matches[1]}")
    reply = f"Your {feedback} is on my reply {matches[0]}"
    if re.search(r"\b(?:bit|part|line|joke)\b", question):
        reply += " I can't tell which bit from the reaction alone."
    return _answer(reply)
