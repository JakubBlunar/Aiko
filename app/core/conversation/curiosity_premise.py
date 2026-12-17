"""A direction can suggest a question. Only the account supports its premise."""
import re

from app.core.conversation.perspective_sources import terms
from app.core.conversation.question_balance import _spoken_line

INVITED = (
    "They invite curiosity about a named subject. You decide whether to ask. "
    "Think of the shortest account they actually gave. What would still be true "
    "if your mental picture were wrong? A suggested question, even one you already "
    "asked, supplies no facts. If interested, ask for a missing detail directly "
    "using the description they gave. Leave out possible answers and assumptions "
    "about the kind of activity, personal roles, location, feelings or outcome."
)
ASK = (
    'Return {"known":"copy their words","question":"your question to them?",'
    '"simpler":"ask for the missing fact in Possible direction?",'
    '"reaction":"one short statement"}. YOU are curious. Ask about the subject '
    'itself. Use their words. Leave out guesses, feelings and options. '
    'Set question null if you prefer just reacting. No tags.'
)
_INVITATION = re.compile(
    r"(?:anything(?: else)? you(?:['’]re| are) curious about|"
    r"what (?:are you curious about|(?:do|did) you want to (?:know|ask)|"
    r"were you wondering)|anything(?: else)? you (?:want|wanted) to (?:ask|know))"
    r"(?: (?:about|for|on))? ([\w,'’ -]{2,90})\?", re.I)


UNKNOWN = (
    "They don't have an answer to a detail you asked about. Acknowledge that "
    "lightly in a few words. Neither yes nor no follows. Your question supplies "
    "no facts. Leave the answer and how they feel open. Give them room to move on "
    "without a follow-up, interpretation, commitment or plan."
)
ACKNOWLEDGE = (
    'Return {"reply":"your short acknowledgment"}. You asked about one detail. '
    'They simply do not know. Take that at face value. Give them space in a '
    'few casual words. Leave out interpretations, promises and questions. Plain text only.'
)
_UNKNOWN = re.compile(
    r"(?:(?:honestly|sorry|well)[, ]+)?(?:(?:I )?(?:don['’]?t|do not) (?:really )?know|"
    r"(?:I(?:['’]m| am) )?not (?:really )?sure|(?:I have )?no (?:idea|clue)|"
    r"I (?:couldn['’]t|can['’]t) (?:say|tell))(?: yet| either)?[.!…]*", re.I)


def unanswered(text, previous):
    """Keep a whole unanswered turn apart from new information or a pivot."""
    return bool(previous and re.fullmatch(r"[^.!?\n]{2,240}\?", previous.strip())
                and _UNKNOWN.fullmatch((text or "").strip()))


def acknowledgment(result, contract=ACKNOWLEDGE):
    line = _spoken_line(result.get("reply")) if isinstance(result, dict) else ""
    if contract == REACT and line.count("?") > 1:
        # A surprised echo and a complete reaction can stand on their own.
        # Retain those words instead of retrying against the old guess.
        opening = re.fullmatch(r"([^.!?\n]+\?\s+[^.!?\n]+[.!])\s+[^.!?\n]+\?", line)
        if opening:
            line = opening[1]
    max_questions = 1 if contract == REACT else 0
    if line.count("?") > max_questions or line.casefold() in contract.casefold():
        return ""
    return line


DETAIL = (
    "They just supplied a detail about someone else's activity. Your preceding "
    "question was a guess. Start afresh from their account. Accept the new "
    "description without reviving or contrasting your earlier interpretation. "
    "Someone telling you what will happen leaves both your attendance and "
    "theirs open. Respond to what interests you about the detail itself. You can "
    "meet a feeling they actually mentioned. Keep it with the person they named."
)
REACT = (
    'Return {"reply":"your short response","alternative":"a simpler reply"}. '
    'You just learned what they meant. In a few ordinary words, respond to the '
    'specific thing they just told you. Stay outside the scene. Nothing says you '
    'will see or hear it. No narration, comparisons, unstated feelings or tags.'
)


def supplied_detail(text, previous, report):
    """A restatement of the subject, or an explicit answer about a third party."""
    if (not previous or not re.fullmatch(r"[^.!?\n]{2,240}\?", previous.strip())
            or not report or not text or len(text) > 250 or "?" in text
            or re.search(r"\b(?:anyway|instead|can you|please|moving on)\b", text, re.I)):
        return False
    subject = re.match(r"^(?!(?:it|he|she|that|there|here|what|who)['’]s )"
                       r"(?:(?:my|our) )?[\w-]+['’]s ([\w-]+)\b", report, re.I)
    if not subject:
        return False
    restated = re.match(r"^(?:(?:no|actually)[, ]+)?it(?:['’]s| is| was) an? "
                        r"([^.!?\n]{1,70})", text, re.I)
    if restated:
        return bool(re.search(rf"\b{re.escape(subject[1])}\b", restated[1], re.I))
    return bool(re.match(r"^(?:yes|yeah|yep)[, ]+(?:she|he|they)\b", text, re.I)
                and len(terms(text)) > 1)


def invited(text, block):
    """Only take this reading for a matching direction that survived cue admission."""
    match = _INVITATION.fullmatch((text or "").strip())
    if not match or not block:
        return False
    subject = match[1].strip()
    if not subject or re.search(r"\b(?:or|and|but|instead)\b", subject, re.I):
        return False
    return any(re.search(rf"(?<!\w){re.escape(subject)}(?!\w)", line, re.I)
               for line in block.splitlines() if line.startswith("  Possible direction: "))


def _supported(question, reports, known):
    """Some forms smuggle a proposed answer into the question itself."""
    from app.core.memory.claim_fidelity import unsupported_clock

    if question.casefold() in ASK.casefold() or re.search(
            r"\b(?:possible direction|quiet curiosity|missing fact)\b", question, re.I):
        return False
    # A day alone still leaves the clock open. Keep a request for the
    # starting time available unless the cited account gives one.
    clock = re.search(r"\b(?:noon|midnight|\d{1,2}(?::\d\d|\s*[ap]m))\b", known, re.I)
    if (clock and re.match(r"^(?:what time|when) (?:does|is|will)\b", question, re.I)
            and re.search(r"\b(?:start|begin|happen|take place)\b", question, re.I)
            and not re.search(r"\b(?:end|finish|close)\b", known, re.I)):
        return False
    if (not re.fullmatch(r"[^.!?\n]+\?", question) or unsupported_clock(question, [reports])
            or re.search(r"\bor\b|\byou (?:want to know|curious about)\b", question, re.I)
            or _INVITATION.fullmatch(question)):
        return False
    # These forms specify a property or an event inside the question. Require
    # support from the person, even with impeccable wording in 'known'.
    for noun in re.findall(r"\b(?:what (?:kind|type|sort) of|which|whose|the same) "
                           r"([\w-]+)", question, re.I):
        if terms(noun) - terms(reports) - {"event", "activity", "occasion"}:
            return False
    return True


def invited_reply(result, reports):
    if not isinstance(result, dict) or "question" not in result:
        return ""
    known = _spoken_line(result.get("known"))
    account = " ".join(reports)
    if (known and terms(known) and terms(known) <= terms(account)
            and _spoken_line(result["question"]).casefold() not in ("", "null")):
        candidates = [_spoken_line(result.get(key)) for key in ("question", "simpler")]
        questions = [q for q in candidates if _supported(q, account, known)]
        if questions:
            # Prefer her original wording on ties. New descriptive material is
            # riskier than asking about the subject as it was actually named.
            familiar = terms(account) | {
                "where", "happening", "taking", "place", "held", "start", "end",
            }
            question = min(questions, key=lambda q: len(terms(q) - familiar))
            return question[:1].upper() + question[1:]
    reaction = _spoken_line(result.get("reaction"))
    return reaction if "?" not in reaction and reaction.lower() not in ASK.lower() else ""
