"""Answer a named, retrospective nickname question from the recipient's words."""
from __future__ import annotations

import re

from app.core.conversation.perspective_sources import near, remarks
from app.core.conversation.practical_answer import PracticalAnswer

_NAME = r"[^\W\d_][^\W\d_'-]*(?:[-'][^\W\d_]+)?"
_QUESTION = re.compile(
    rf"(?:who was (?:the nickname ({_NAME})|({_NAME}) a nickname) for(?: between us)?|"
    rf"was ({_NAME}) (?:your nickname or mine|my nickname or yours|for me or for you)|"
    rf"do you remember ({_NAME})(?: coming up)?\? who was that nickname for(?: between us)?|"
    rf"do you remember the nickname ({_NAME})\? (?:who was it for(?: between us)?|"
    rf"(?P<current>what would you like me to call you now)))\?", re.I,
)
_SCOPE = r"on stage only|only on stage|for this (?:performance|show|game|scene) only|just this once"
_GRANT = re.compile(
    rf"(?:please |you can |you may |feel free to )?call me ({_NAME})"
    rf"(?: (?:if you like|too))?(?: ({_SCOPE}))?[.!]?"
    rf"(?: offstage I'm {_NAME}[.!]?)?", re.I)
_RETIRE = re.compile(
    rf"(?:please )?(?:stop calling|don't call|do not call) me ({_NAME})(?: anymore)?[.!]?"
    rf"(?: I'd rather just be {_NAME}[.!]?)?", re.I)
_SWAP = re.compile(
    rf"(?:I've changed my mind\. )?(?:please )?call me ({_NAME}) instead of ({_NAME})[.!]?", re.I)
_ASK = re.compile(rf"(?:can|could|may) I call you ({_NAME})\?", re.I)
_YES = re.compile(r"(?:yes(?:, please)?|please do|sure|I'd like that|you can call me that)[.!]?",
                  re.I)
_LIMITED = re.compile(rf"(?:(?:yes|sure),? (?:but )?)?({_SCOPE})[.!]?", re.I)
_NO = re.compile(rf"(?:no(?:,? thanks)?|please don't|I'd rather not)[.!]?"
                 rf"(?: I prefer {_NAME}[.!]?)?", re.I)


def _line(row):
    return " ".join(row["content"].replace("’", "'").split())


def _answer_to_offer(db, rows, index, name):
    """Check actual adjacency. A filtered or missing intervening turn breaks the pair."""
    if index + 1 >= len(rows):
        return "proposed", ""
    offer, response = rows[index:index + 2]
    if response["role"] == offer["role"] or not near(offer, response):
        return "proposed", ""
    text = _line(response)
    if _NO.fullmatch(text):
        answer = ("declined", "")
    elif scope := _LIMITED.fullmatch(text):
        answer = ("accepted", scope[1].casefold())
    elif _YES.fullmatch(text) or re.fullmatch(
        rf"Yes, I like {re.escape(name)}\. You can call me that[.!]?", text, re.I,
    ):
        answer = ("accepted", "")
    else:
        return "proposed", ""
    following = db.get_messages_after(offer["session_id"], after_id=offer["message_id"], limit=1)
    if not following or following[0].id != response["message_id"]:
        return "proposed", ""
    return answer


def _describe(name, role, status, detail):
    recipient = "you" if role == "user" else "me"
    speaker = "You" if role == "user" else "I"
    if status == "retired":
        return (f"You asked me to stop calling you {name}." if role == "user"
                else f"I asked you to stop calling me {name}.")
    if status == "changed":
        return f"{speaker} asked to go by {detail} instead of {name}."
    if status == "declined":
        return f"{speaker} turned down {name} as a nickname."
    if status == "proposed":
        return f"{name} came up for {recipient}, but I can't find a clear yes."
    if detail:
        scope = detail.casefold().replace("this ", "that ")
        return f"{name} was for {recipient}, {scope}."
    return (f"You said I could call you {name}." if role == "user"
            else f"I said yes to you calling me {name}.")


def nickname_question(text):
    return _QUESTION.fullmatch(" ".join((text or "").split()))


def nickname_answer(text, db, owner, session_key, current_id):
    """Look up only single-purpose questions. Never set or change an address preference."""
    question = nickname_question(text)
    if not question or not owner or not session_key.startswith(owner + ":") or (
        session_key.endswith(":noremember") or session_key == owner + ":"
    ):
        return PracticalAnswer()
    name = next(value for value in question.groups() if value)
    key = name.casefold()
    if key in {"that", "it", "this", "you", "me", "us", "who", "what"}:
        return PracticalAnswer()
    rows = remarks(db, owner, session_key, current_id)
    states = {}
    for index, row in enumerate(rows):
        line = _line(row)
        if key not in line.casefold():
            continue
        role = row["role"]
        if (match := _SWAP.fullmatch(line)) and match[2].casefold() == key:
            states[role] = ("changed", match[1])
        elif (match := _RETIRE.fullmatch(line)) and match[1].casefold() == key:
            states[role] = ("retired", "")
        elif (match := _GRANT.fullmatch(line)) and match[1].casefold() == key:
            states[role] = ("accepted", match[2] or "")
        elif (match := _ASK.fullmatch(line)) and match[1].casefold() == key:
            recipient = "user" if role == "assistant" else "assistant"
            status, detail = _answer_to_offer(db, rows, index, name)
            if status != "proposed" or recipient not in states:
                states[recipient] = (status, detail)
    if question["current"]:
        # A previous choice can inform her answer, but someone else's
        # nickname tells us nothing about what she would like now.
        if "assistant" not in states:
            return PracticalAnswer()
        states = {"assistant": states["assistant"]}
    reply = " ".join(_describe(name, role, *value) for role, value in states.items())
    if not reply:
        reply = f"I can't find where either of us chose {name} as a nickname."
    return PracticalAnswer("The question is about a past naming exchange. " + reply, reply)


_RESET = re.compile(
    r"\b(?:no (?:more )?(?:nicknames?|pet names?)|(?:stop|quit) (?:using|calling)|"
    r"(?:don't|do not|never|rather you didn't|please don't) (?:use|call)|"
    r"(?:just|please|only|rather you) (?:use|call me)|"
    r"(?:stick (?:to|with)|go back to) (?:my |the )?(?:real )?name|"
    r"(?:that|the) nickname|i'd rather (?:just )?be)\b", re.I,
)
_NON_NAMES = {"back", "today", "tomorrow", "tonight", "now", "later", "soon", "please",
              "again", "sometime", "anytime", "that", "it", "this", "instead", "too", "then"}


_ACTOR = r"(?P<who>i|we)(?:'m|'re| am| are)"
_ACTIVITY = r"(?P<activity>[a-z-]+ing)"
_PAUSE = re.compile(
    rf"(?:(?:please|just) )?(?:use (?:only )?my (?:real |usual )?name|no nicknames) "
    rf"while {_ACTOR} {_ACTIVITY}[.!]?", re.I)
_FINISHED = re.compile(
    rf"(?P<who>i|we)(?:(?:'m|'re| am| are) done|(?:'ve| have)? finished) {_ACTIVITY}[.!]?",
    re.I)


def nickname_style(db, owner, session_key, current_id):
    """Offer one recent user-approved address. Aiko's own use never renews it."""
    from datetime import timedelta

    from app.core.infra import timephrase

    if not owner or not session_key or not hasattr(db, "messages_in_range"):
        return ""
    rows = remarks(db, owner, session_key, current_id,
                   start=timephrase.now() - timedelta(days=14))
    name = ""
    used = -1
    pauses = set()
    for index, row in enumerate(rows):
        line = _line(row)
        if row["role"] == "assistant":
            if match := _ASK.fullmatch(line):
                status, scope = _answer_to_offer(db, rows, index, match[1])
                if status == "accepted":
                    used = index
                    name = "" if scope else match[1]
                elif status == "declined" and name.casefold() == match[1].casefold():
                    name = ""
            continue
        # A temporary request suspends the offer without refreshing its source.
        if pause := _PAUSE.fullmatch(line.casefold()):
            pauses.add(pause.groups())
            continue
        if finished := _FINISHED.fullmatch(line.casefold()):
            pauses.discard(finished.groups())
            continue
        if swap := _SWAP.fullmatch(line):
            name = swap[1]
        elif grant := _GRANT.fullmatch(line):
            name = "" if grant[2] else grant[1]
        elif _RETIRE.fullmatch(line) or _RESET.search(line) or (
            name and name.casefold() in line.casefold()
            and re.search(r"\b(?:only|anymore|hate|dislike|prefer|not|no|never|stop|don't|"
                          r"retire|drop)\b", line, re.I)
        ):
            name = ""
    if pauses:
        return " Skip nicknames this time."
    if not name or not name[0].isupper() or name.casefold() in _NON_NAMES or len(name) > 24:
        return ""
    if any(row["role"] == "assistant" and re.search(
            rf"(?<!\w){re.escape(name)}(?!\w)", row["content"], re.I)
            for row in rows[max(used + 1, len(rows) - 6):]):
        return " Skip nicknames this time."
    return (f" They welcomed {name} as a nickname for themselves. You can greet them as "
            f"{name} if you like. No need to mention the choice.")
