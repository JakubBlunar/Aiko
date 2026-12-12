"""Answer narrow questions about recorded feedback using current message rows."""

from __future__ import annotations

import re

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.relationship.reaction_targets import counts, gesture_label, reference
from app.core.relationship.user_reactions import REACTION_KINDS

_WHICH = r"(?:which|what) (?:one|bit|part|line|joke|message|reply|bubble|response)"
_KINDS = "|".join((*REACTION_KINDS, "eye roll", "thumbs up", "laughing"))
_LOOKUP = re.compile(
    rf"(?:what did i mean by|why did i (?:leave|send|tap)) (?:my|that|the) "
    rf"(?P<meaning>{_KINDS})(?: reaction)?|"
    rf"(?:{_WHICH} (?:got|had|has) my (?P<kind>{_KINDS})(?: reaction)?|"
    rf"(?:{_WHICH}|what) did i (?:react to with|put|leave|give|tap) "
    rf"(?:(?:a|an|my) )?(?P<other>{_KINDS})(?: reaction)?(?: on| to)?|"
    rf"(?:{_WHICH}|what) did i (?P<verb>heart|laugh at|react to)|"
    rf"{_WHICH} i (?P<past>hearted|laughed at|reacted to)|"
    rf"{_WHICH} (?P<indirect>made me laugh))"
)
_RETURN = re.compile(r"did i ([a-z]+)(?: you)? back")
_EXPLANATION = re.compile(
    rf"(?:my|that|the) (?P<kind>{_KINDS})(?: reaction)? (?:was for|meant|was about) "
    rf"(?P<detail>.+)", re.I,
)
_LAUGH = re.compile(r"I laughed at (.+)", re.I)
_CORRECTION = re.compile(r"^(?:actually|correction|sorry|no|I mean)[,:]?\s+", re.I)
_NAMES = {"thumbs": "thumbs up", "eyeroll": "eye roll"}
_ALIASES = {"laugh at": "laugh", "laughing": "laugh", "made me laugh": "laugh",
            "eye roll": "eyeroll", "thumbs up": "thumbs", "react to": "",
            "hearted": "heart", "laughed at": "laugh", "reacted to": ""}


def _answer(reply):
    return PracticalAnswer("Use only the reaction recorded on the whole reply. " + reply, reply)


def _explanation(db, key, target, kind, history):
    """Keep the speaker's words, including negation, separate from the button.

    Check only the adjacent exchange and its corrections. Re-read the rows
    in case a user has since edited or deleted an explanation.
    """
    visible = {r.id for r in history[-12:]}
    if target.id not in visible:
        return ""
    words = ""
    for row in db.get_messages_after(key, after_id=target.id, limit=12):
        if row.id not in visible:
            break
        if row.role != "user":
            continue
        line = " ".join(row.content.split())
        correction = _CORRECTION.match(line)
        if words and not correction:
            break
        if not 1 <= len(line) <= 180 or re.search(r'[?<>\[\]{}*"“”]', line):
            return ""
        body = line[correction.end():] if correction else line
        if match := _EXPLANATION.fullmatch(body):
            label = match["kind"].casefold()
            if _ALIASES.get(label, label) != kind:
                return ""
        elif kind == "laugh" and (match := _LAUGH.fullmatch(body)):
            # A report about another joke is not an explanation of this one.
            from app.core.conversation.perspective_sources import terms

            focus = re.split(r"[,;]|\b(?:not|rather than)\b", match[1],
                             maxsplit=1, flags=re.I)[0]
            anchors = terms(focus) - {"bit", "part", "line", "joke", "thing"}
            if not anchors.intersection(terms(target.content)):
                return ""
        else:
            return ""
        words = line
    return words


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
    meaning = bool(match["meaning"])
    implied = meaning or requested in {"made me laugh", "laugh at", "laughed at"}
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
            matches.append((row, target))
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
        return _answer(f"I see that on more than one reply, including {matches[0][1]} "
                       f"and {matches[1][1]}")
    row, target = matches[0]
    part = re.search(r"\b(?:bit|part|line|joke)\b", question)
    if meaning or part:
        words = _explanation(db, key, row, kind, history)
        if words:
            return PracticalAnswer("Recall the speaker's own explanation of their reaction.",
                                   f"You said, “{words}”")
    if meaning:
        return _answer(f"I see your {feedback} on my reply {target} "
                       "I can't tell what you meant from that alone.")
    reply = f"Your {feedback} is on my reply {target}"
    if part:
        reply += " I can't tell which bit from the reaction alone."
    return _answer(reply)
