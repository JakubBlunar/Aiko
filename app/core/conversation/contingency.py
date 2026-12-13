"""Follow a stated conditional agreement through confirmation and later changes."""
from itertools import islice
import re

from app.core.conversation.practical_answer import PracticalAnswer


_CLOCK = r"(?:noon|midnight|\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2})"
_SUBJECT = r"(?:the [\w-]+|[\w'-]+)"
_BRANCH = r"([\w'-]+?)(?: will|'ll) ([\w -]+)"
_AGREEMENT = rf"If ({_SUBJECT}) confirms (by|before) ({_CLOCK}),\s*"
_OTHERWISE = r"[.;]\s*otherwise[,]?\s+"
_PLAN = re.compile(_AGREEMENT + _BRANCH + _OTHERWISE + _BRANCH + r"\.", re.I)
_MEET_ASK = re.compile(r"where (?:should|do) we meet(?: under (?:that|the|our) plan)?\?", re.I)
_LOCATION = r"(we)(?: will|'ll)? (use (?:it|the [\w -]+)|meet (?:in|at|by) [\w -]+)"
_MEET_PLAN = re.compile(_AGREEMENT + _LOCATION + _OTHERWISE + _LOCATION + r"\.", re.I)
_RESPONSIBLE = re.compile(r"(?:whose turn is it|who(?: is|'s) responsible|"
                          r"which plan (?:applies|are we following)|who is on duty)\?", re.I)
_RESULT = re.compile(r"(?:do we (?:have|already have)|did we get) (?:the|a|an) "
                     r"([\w-]+)(?: yet)?\?", re.I)
_PLAN_QUESTION = re.compile(r"\b(?:backup|fallback|which plan|on the hook|supposed to|"
                            r"should .{1,30} (?:bring|pick up|collect|bake))\b", re.I)
_WAITING = re.compile(
    rf"(?:(?:it is|it's) (?P<now>{_CLOCK})(?: now)?[,]? and |as of (?P<asof>{_CLOCK}),? )"
    rf"(?P<party>{_SUBJECT}) (?:still )?(?:has|had)(?:n't| not) confirmed(?: yet)?", re.I)
_NOW = re.compile(rf"(?:it is|it's) ({_CLOCK})(?: now)?", re.I)
_GUIDANCE = (
    "Read the user's conditional agreement. Identify the trigger and deadline, then use "
    "what was actually reported. Distinguish a reply from confirmation, a suggested exception "
    "from a joint decision, and responsibility from a completed action. Answer the requested "
    "part. Silence only covers the party and time actually checked. A later clock reading "
    "alone doesn't extend that observation. Ask about timing only if the answer depends on it."
)


def _minutes(clock):
    clock = clock.lower().replace(" ", "")
    if clock in ("midnight", "noon"):
        return 0 if clock == "midnight" else 720
    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(am|pm)?", clock)
    h, m, period = int(match[1]), int(match[2] or 0), match[3]
    if m >= 60 or h >= 24 or (period and not 1 <= h <= 12):
        return None
    # An unqualified 1:00 through 11:59 could refer to either half of the day.
    if not period and 1 <= h < 12 and not clock.startswith("0"):
        return None
    if period:
        h = h % 12 + (12 if period == "pm" else 0)
    return h * 60 + m


def _in_time(stamp, rule, cutoff):
    return stamp <= cutoff if rule.casefold() == "by" else stamp < cutoff


def _action(subject, verb):
    if subject.casefold() == "i":
        return f"you'll {verb}"
    if subject.casefold() == "we":
        return f"you'll {verb} together"
    return f"{subject} will {verb}"


def check_contingency(text, recent_users=()):
    if not text:
        return PracticalAnswer()
    # A current agreement supersedes earlier scenarios. Otherwise keep every
    # intervening user update so an unrecognized correction prevents a shortcut.
    current = text.strip().replace("’", "'")
    question = re.split(r"(?<=[.!?])\s+|\n+", current)[-1]
    result = _RESULT.fullmatch(question)
    responsible_question = _RESPONSIBLE.fullmatch(question)
    meeting = _MEET_ASK.fullmatch(question)
    if not (meeting or result or responsible_question or _PLAN_QUESTION.search(question)):
        return PracticalAnswer()
    parts = [current]
    for prior in islice(recent_users, 4):
        if re.search(r"\bif\b", parts[0], re.I):
            break
        parts.insert(0, prior.strip().replace("’", "'"))
    source = "\n".join(parts)
    if not re.search(r"\bif\b", source, re.I) or not re.search(
            r"\b(?:otherwise|if not|backup plan)\b", source, re.I):
        return PracticalAnswer()
    plan = _MEET_PLAN.match(source) if meeting else _PLAN.match(source)
    if meeting and not plan:
        return PracticalAnswer()
    guide = PracticalAnswer(_GUIDANCE)
    if not plan:
        return guide
    party, rule, deadline, yes, first, no, second = plan.groups()
    if meeting:
        if first.casefold() == "use it":
            if not party.casefold().startswith("the "):
                return guide
            first = f"use {party}"
        if second.casefold() == "use it":
            return guide
    if not (meeting or result or responsible_question):
        return guide
    if result and not re.search(rf"\b{re.escape(result[1])}\b", first + " " + second, re.I):
        return PracticalAnswer()
    if (yes.lower() == "you" or no.lower() == "you"
            or any(re.search(r"\b(?:if|unless|except|before|after|when|or|maybe|but|"
                             r"my|our|mine|ours|me|us|you|your)\b", v, re.I)
                   for v in (first, second))):
        return guide
    cutoff = _minutes(deadline)
    evidence = source[plan.end():-len(question)].strip()
    availability = None
    responsible = None
    confirmed = accepted = complete = False
    offered = False
    last_wait = None
    arrivals = ()
    read_at = None
    before_deadline = False
    party_name = re.escape(party)
    for line in filter(None, re.split(r"(?<=[.!?])\s+|\n+", evidence)):
        if _RESPONSIBLE.fullmatch(line) or _RESULT.fullmatch(line):
            continue
        fact = line.strip().rstrip(".")
        status = re.fullmatch(
            r"([A-Z][a-z]+) is (free|available|away|unavailable|busy)( all week)?", fact)
        if status and not result:
            if availability or status[1] not in {yes, no}:
                return guide
            availability = status
            continue
        wait = _WAITING.fullmatch(fact)
        if wait:
            if wait["party"].casefold() != party.casefold():
                if not result and evidence.rstrip(".") == fact:
                    return PracticalAnswer(
                        _GUIDANCE, f"That update was about {wait['party']}. "
                        f"Did {party} confirm {rule} {deadline}?")
                return guide
            observed = _minutes(wait["now"] or wait["asof"])
            if (confirmed or accepted or read_at is not None or observed is None or cutoff is None
                    or (last_wait is not None and observed < last_wait)):
                return guide
            last_wait = observed
            before_deadline = bool(wait["now"]) and line in current and _in_time(
                observed, rule, cutoff)
            if not _in_time(observed, rule, cutoff):
                responsible = False
            continue
        # A clock update is not a new check with the party.
        clock = _NOW.fullmatch(fact)
        if clock and last_wait is not None:
            now = _minutes(clock[1])
            if now is None or now < last_wait:
                return guide
            before_deadline = line in current and _in_time(now, rule, cutoff)
            continue
        read = re.fullmatch(
            rf"I (?:only )?read ({party_name}'s confirmation|it) at ({_CLOCK})", fact, re.I)
        if read:
            stamp = _minutes(read[2])
            if (stamp is None or cutoff is None or read_at is not None or accepted
                    or (read[1].lower() == "it" and not confirmed)
                    or (last_wait is not None and stamp <= last_wait)
                    or any(t is not None and t > stamp for t in arrivals)):
                return guide
            read_at = stamp
            before_deadline = False
            # Reading it proves it existed by then. Reading it late doesn't date its arrival.
            if _in_time(stamp, rule, cutoff):
                if responsible is False:
                    return guide
                responsible = True
            continue
        confirmation = re.fullmatch(
            rf"(?P<fix>(?:correction|actually|wait), )?"
            rf"(?:{party_name} (?:first )?confirmed|{party_name}'s first confirmation "
            rf"(?:came|arrived))(?: at (?:(?P<one>{_CLOCK})|either (?P<a>{_CLOCK}) "
            rf"or (?P<b>{_CLOCK})))?", fact, re.I)
        if confirmation:
            if (confirmed and not confirmation["fix"]) or accepted:
                return guide
            confirmed = True
            before_deadline = False
            arrivals = tuple(_minutes(confirmation[k]) for k in ("one", "a", "b")
                             if confirmation[k])
            if any(t is not None and ((last_wait is not None and t <= last_wait)
                                       or (read_at is not None and t > read_at))
                   for t in arrivals):
                return guide
            # Recompute after a correction. Keep independent observations, never
            # the earlier reported time. Alternatives suffice if both imply one branch.
            responsible = None
            if cutoff is not None:
                if last_wait is not None and not _in_time(last_wait, rule, cutoff):
                    responsible = False
                elif read_at is not None and _in_time(read_at, rule, cutoff):
                    responsible = True
                elif arrivals and None not in arrivals:
                    branches = {_in_time(t, rule, cutoff) for t in arrivals}
                    if len(branches) == 1:
                        responsible = branches.pop()
            continue
        if re.fullmatch(rf"{party_name} (?:didn't|did not) confirm {rule} {deadline}",
                        fact, re.I):
            if confirmed or accepted or read_at is not None:
                return guide
            confirmed, responsible = True, False
            continue
        if re.fullmatch(rf"{party_name} (?:texted|called) at {_CLOCK} to say they'd "
                        r"(?:let us know|confirm) later", fact, re.I):
            continue
        offer = rf"(?:take|accept) {party_name}'s late offer"
        if re.fullmatch(rf"I (?:suggested|proposed) (?:we )?{offer}", fact, re.I):
            offered = True
            continue
        group = rf"(?:we|{re.escape(no)} and I|I and {re.escape(no)})"
        if re.fullmatch(rf"{group} agreed to {offer}", fact, re.I):
            if yes.lower() != "i" or not re.match(r"(?:pick up|collect)\b", first, re.I):
                return guide
            accepted = responsible = True
            continue
        if result and re.fullmatch(
                rf"(?:{re.escape(no)}|{re.escape(yes)}) (?:brought the (?:finished )?"
                rf"{re.escape(result[1])}|[\w-]+ the {re.escape(result[1])} and brought it here)",
                fact, re.I):
            complete = True
            continue
        # A prior change of subject can leave a bare "Whose turn is it?"
        # referring to a different agreement entirely.
        return PracticalAnswer() if current == question else guide
    picked, fallback = _action(yes, first), _action(no, second)
    if result:
        if complete:
            reply = f"Yes, you mentioned receiving the {result[1]}."
        else:
            reply = f"You haven't mentioned receiving the {result[1]} yet."
            if responsible is not None:
                reply += " Under the agreement, " + (picked if responsible else fallback) + "."
    elif responsible is None and before_deadline:
        reply = (f"The confirmation window is still open. If {party} confirms {rule} "
                 f"{deadline}, {picked}. "
                 f"Otherwise, {fallback}.")
    elif responsible is None:
        gap = ("The last check was before the cutoff. "
               if last_wait is not None and last_wait < cutoff and not confirmed else "")
        reply = (f"{gap}Did {party} confirm {rule} {deadline}? If so, {picked}. "
                 f"Otherwise, {fallback}.")
    elif accepted:
        reply = f"You agreed to the late offer, so {picked}."
    elif responsible:
        reply = f"The confirmation met the cutoff, so under your plan {picked}."
    else:
        reply = f"The cutoff passed without a timely confirmation, so under your plan {fallback}."
        if offered:
            reply += " Taking the late offer is still a suggestion."
    if availability and responsible is not None:
        assigned = yes if responsible else no
        if availability[1] == assigned and availability[2] not in {"free", "available"}:
            reply += (f" But {availability[0]}, so that may need a new arrangement.")
    return PracticalAnswer(_GUIDANCE, reply)
