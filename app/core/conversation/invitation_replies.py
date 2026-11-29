"""Read an invitation's reporting rule and an empty inbox from contiguous user turns."""
import re


NO_REPLY = re.compile(
    r"\b(?:(?:nobody|no one)(?:'s| has| had)? (?:replied|responded|got back to me)|"
    r"(?:still )?no (?:repl(?:y|ies)|responses?)|"
    r"(?:I )?(?:haven't|hadn't|have not|had not) heard back(?: from anyone)?)"
    r"(?: yet)?\b", re.I,
)
TURNOUT = re.compile(
    r"(?:(?:so|then)[, ]+)?(?:does (?:that|this|their silence|no response) mean "
    r"(?:(?:nobody|no one|everyone)(?:'s| is) coming|they(?:'re| are) all coming)|"
    r"is (?:anyone|everyone|nobody) coming|(?:should|can) I count everyone in)\?", re.I,
)
_FOLLOWUP = re.compile(r"what (?:can|should) I (?:make of|infer from) (?:that|their silence)\?",
                       re.I)
_QUIET = re.compile(r"(?:still nothing|nothing yet|not a peep)(?: from anyone)?", re.I)
_CORRECTION = re.compile(r"^actually,?\s+", re.I)
_INVITED = re.compile(r"I (?:also )?invited [\w '-]{2,75}", re.I)
_IN_PERSON = re.compile(r"([A-Z][\w'-]+) (?:told me|said) in person (?:that )?"
                        r"((?:(?:he|she)(?:'s| is)|they(?:'re| are)) (?:not )?coming)")
_ADDRESSEES = r"(?:them|everyone|people|(?:the|my|our) [\w-]+)"
_REPORTED = re.compile(rf"I (?:asked|told) {_ADDRESSEES} to (.+)", re.I)
_RECIPIENTS = re.compile(r"I (?:only )?asked (?:only )?(?:anyone|people|those) who (.+?) "
                         r"to (.+)", re.I)
_QUOTED = re.compile(
    rf"""(?:my (?:invite|invitation|message) said|I told {_ADDRESSEES})[:,]?\s*(["'])(.+)\1""",
    re.I,
)
_ACTION = re.compile(
    r"(?:(?:please|just|only) )*(?:reply|respond|RSVP|let me know|(?:text|message|ping) me|"
    r"send me a text|give me a shout|drop me a line)(?: by (?P<cutoff>noon|midnight|"
    r"\d{1,2}(?::\d{2})?\s*[ap]m))?", re.I,
)
_ATTEND = r"(?:come|attend|make it|join us)"
_CONDITION = re.compile(
    rf"(?P<person>you|they)(?:(?P<negative> (?:can't|cannot|couldn't|"
    rf"(?:can|could) not) {_ATTEND}|(?:'re| (?:are|were)) (?:out|not coming)|"
    rf" (?:aren't|weren't) coming)|"
    rf" (?:can|could) {_ATTEND}|(?:'re| (?:are|were)) (?:in|coming))", re.I,
)
_NO_RULE = re.compile(r"I (?:didn't|did not) ask (?:them )?for replies", re.I)
_NOW = re.compile(r"It's ((?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
                  r"1[0-2]|[1-9]) in the (?:morning|afternoon|evening))", re.I)
_EVENT_DAY = re.compile(r"(?:the )?([\w-]+)(?:'s| is) on (?:monday|tuesday|wednesday|thursday|"
                        r"friday|saturday|sunday)", re.I)
_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})


def sentences(text):
    text = text.strip().translate(_QUOTES)
    return re.split(r"""(?<=[.!?])\s+|(?<=[.!?]["'])\s+|\n+""", text)


def _rule(sentence):
    sentence = _CORRECTION.sub("", sentence)
    reported = _REPORTED.fullmatch(sentence)
    if reported:
        directive, person = reported[1], "they"
    elif recipients := _RECIPIENTS.fullmatch(sentence):
        directive, person = f"{recipients[2]} if they {recipients[1]}", "they"
    elif quoted := _QUOTED.fullmatch(sentence):
        directive, person = quoted[2].rstrip(".!"), "you"
    else:
        return None
    directive = directive.casefold()
    if directive.startswith("if "):
        condition, _, action = directive[3:].partition(",")
    else:
        action, _, condition = directive.partition(" if ")
        action = action.removesuffix(" only")
    request = _ACTION.fullmatch(action.strip())
    attendance = _CONDITION.fullmatch(condition.strip())
    if request and attendance and attendance["person"] == person:
        return bool(attendance["negative"]), request["cutoff"]
    return None


def _read_account(facts):
    if not facts or not (NO_REPLY.fullmatch(facts[-1]) or _QUIET.fullmatch(facts[-1])):
        return ""
    setup = facts[:-1]
    invitation = setup[0] if setup and _INVITED.fullmatch(setup[0]) else ""
    if invitation:
        setup = setup[1:]
    if len(setup) >= 2 and _CORRECTION.match(setup[1]) and _rule(setup[0]):
        setup = setup[1:]
    if len(setup) == 1 and _NO_RULE.fullmatch(setup[0]):
        return ("You didn't ask for replies, so the silence tells you very little "
                "about who will come.")
    if len(setup) not in (1, 2) or not (rule := _rule(setup[0])):
        return ""
    declined, cutoff = rule
    status = ("no one has replied to say they can't come" if declined else
              "no one has replied to say they can come")
    prefix = "So far "
    if len(setup) == 2:
        if _INVITED.fullmatch(setup[1]):
            return ("Did you give that group the same RSVP instructions? Their silence "
                    "alone leaves the headcount open.")
        if person := _IN_PERSON.fullmatch(setup[1]):
            return (f"{person[1]} said in person {person[2]}. The empty inbox doesn't "
                    "settle the rest of the headcount.")
        timing = setup[1].casefold()
        if timing == "the deadline has passed" or (cutoff and timing == cutoff + " has passed"):
            prefix = "The reply deadline has passed and "
        elif timing == "there's still time to reply":
            prefix = "There's still time to reply. So far "
        elif cutoff and (now := _NOW.fullmatch(timing)):
            prefix = f"At {now[1]}, with replies due by {cutoff}, "
        else:
            event = _EVENT_DAY.fullmatch(timing)
            if not event or not re.search(rf"\b(?:to|for) (?:(?:a|an|the) )?"
                                          rf"{re.escape(event[1])}$", invitation, re.I):
                return ""
    return prefix + status + ". That alone leaves the headcount open."


def invitation_reply(parts, ask, recent_users):
    if not (TURNOUT.fullmatch(ask) or _FOLLOWUP.fullmatch(ask)):
        return ""
    # Try the shortest complete account first, including every intervening
    # sentence. A newer self-contained rule can replace an older one.
    facts = [part.rstrip(".!") for part in parts]
    for prior in ("", *recent_users):
        if prior:
            facts[:0] = [part.rstrip(".!") for part in sentences(prior)]
        if answer := _read_account(facts):
            return answer
    return ""
