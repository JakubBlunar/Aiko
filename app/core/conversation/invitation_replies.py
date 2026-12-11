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
    r"is (?:anyone|everyone|nobody) coming|(?:should|can) I count everyone in|"
    r"do we know who(?:'s| is) coming)\?", re.I,
)
_FOLLOWUP = re.compile(r"what (?:can|should) I (?:make of|infer from) (?:that|their silence)\?",
                       re.I)
_QUIET = re.compile(r"(?:still nothing|nothing yet|not a peep)(?: from anyone)?", re.I)
_CORRECTION = re.compile(r"^actually,?\s+", re.I)
_REVISED = re.compile(
    r"""(?:then )?I (?:changed|updated) (?:my|the) (?:invitation|invite|message) """
    r"""to (?:say|read)[:,]?\s*(["'])(.+)\1""", re.I,
)
_INSTEAD = re.compile(r"(?:then )?(I (?:asked|told) (?:them|everyone) to .+) instead", re.I)
_WITHDRAWN = re.compile(
    r"(?:then )?I told (?:them|everyone) (?:that )?they (?:didn't|did not|don't|do not) "
    r"need to (?:reply|respond|RSVP)(?: anymore| after all)?", re.I,
)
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
_FUTURE_ATTEND = rf"(?:be there|{_ATTEND})"
_CONDITION = re.compile(
    rf"(?P<person>you|they)(?:(?P<negative> (?:can't|cannot|couldn't|"
    rf"(?:can|could) not) {_ATTEND}|(?:'re| (?:are|were)) (?:out|not coming)|"
    rf" (?:aren't|weren't) coming)|(?P<absent> (?:won't|wouldn't|will not|would not) "
    rf"{_FUTURE_ATTEND})|"
    rf" (?:can|could) {_ATTEND}|(?:'re| (?:are|were)) (?:in|coming)|"
    rf"(?P<present>(?:'ll|'d| will| would) {_FUTURE_ATTEND}))", re.I,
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


def _rule(sentence, *, invited):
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
    if invited and directive.endswith(" either way"):
        if request := _ACTION.fullmatch(directive.removesuffix(" either way")):
            return "say yes or no", request["cutoff"]
    either_way = False
    if directive.startswith("if "):
        condition, _, action = directive[3:].partition(",")
    elif " whether " in directive:
        action, _, condition = directive.partition(" whether ")
        either_way = True
        condition = condition.removeprefix("or not ").removesuffix(" or not")
    else:
        action, _, condition = directive.partition(" if ")
        action = action.removesuffix(" only")
    request = _ACTION.fullmatch(action.strip())
    attendance = _CONDITION.fullmatch(condition.strip())
    if request and attendance and attendance["person"] == person:
        if either_way:
            return "say yes or no", request["cutoff"]
        if attendance["absent"] or attendance["present"]:
            response = "say they won't be there" if attendance["absent"] else "say they'll be there"
            return response, request["cutoff"]
        response = "say they can't come" if attendance["negative"] else "say they can come"
        return response, request["cutoff"]
    return None


def _quiet(fact):
    return NO_REPLY.fullmatch(fact) or _QUIET.fullmatch(fact)


def _deadline_passed(fact, cutoff):
    timing = fact.casefold()
    return timing == "the deadline has passed" or (cutoff and timing == cutoff + " has passed")


def _amendment(facts):
    """A new instruction cannot explain an inbox check made before it was issued."""
    invited = bool(facts and _INVITED.fullmatch(facts[0]))
    account = facts[1:] if invited else facts
    if len(account) < 2 or not _rule(account[0], invited=invited):
        return ""
    index = 2 if _quiet(account[1]) else 1
    if index >= len(account):
        return ""
    change, later = account[index], account[index + 1:]
    if _WITHDRAWN.fullmatch(change):
        if later and _quiet(later[-1]):
            later = later[:-1]
        if not later:
            return ("You took back the request for replies. Silence doesn't tell you "
                    "who's coming.")
        if len(later) == 1 and (person := _IN_PERSON.fullmatch(later[0])):
            return (f"{person[1]} said in person {person[2]}. Since replies are optional "
                    "now, the rest of the headcount is open.")
        return ""
    if revised := _REVISED.fullmatch(change):
        replacement = f'My invitation said: "{revised[2]}"'
    elif instead := _INSTEAD.fullmatch(change):
        replacement = instead[1]
    else:
        return ""
    if not _rule(replacement, invited=invited):
        return ""
    if not later and index == 2:
        return ("You checked before changing the instructions. I don't know whether "
                "anyone replied afterward.")
    return _read_account([*facts[:1], replacement, *later] if invited else [replacement, *later])


def _read_account(facts):
    if not facts:
        return ""
    current_quiet = _quiet(facts[-1])
    if not current_quiet and not (len(facts) >= 2 and _quiet(facts[-2])):
        return ""
    setup = facts[:-1] if current_quiet else facts
    invitation = setup[0] if setup and _INVITED.fullmatch(setup[0]) else ""
    if invitation:
        setup = setup[1:]
    if len(setup) >= 2 and _CORRECTION.match(setup[1]) and _rule(setup[0], invited=invitation):
        setup = setup[1:]
    if len(setup) == 1 and _NO_RULE.fullmatch(setup[0]):
        return ("You didn't ask for replies, so the silence tells you very little "
                "about who will come.")
    if not setup or not (rule := _rule(setup[0], invited=invitation)):
        return ""
    response, cutoff = rule
    updates = setup[1:]
    if len(updates) == 2 and _quiet(updates[0]) and _deadline_passed(updates[1], cutoff):
        if not current_quiet:
            return (f"At your last update, no one had replied to {response}. The deadline has "
                    "passed, but I don't know whether any replies came in after that update.")
        updates = updates[1:]
    if not current_quiet or len(updates) > 1:
        return ""
    status = "no one has replied to " + response
    prefix = "So far "
    if updates:
        update = updates[0]
        if _INVITED.fullmatch(update):
            return ("Did you give that group the same RSVP instructions? Their silence "
                    "alone leaves the headcount open.")
        if person := _IN_PERSON.fullmatch(update):
            return (f"{person[1]} said in person {person[2]}. The empty inbox doesn't "
                    "settle the rest of the headcount.")
        timing = update.casefold()
        if _deadline_passed(timing, cutoff):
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
        if answer := _amendment(facts) or _read_account(facts):
            return answer
    return ""
