"""Separate the basis of a past decision from what was learned afterward."""
import json
import re

from app.core.conversation.perspective_sources import evidence, near, remarks, terms
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.spoken_count import COUNT as _COUNT, count_value as _count_value


def familiarity_check(previous, current):
    """Compare the same explicit knowledge gap across two situations."""
    basis = re.fullmatch(
        r"(?:last time|before),? ([\w -]{1,50}) helped because (?:I|we) "
        r"(?:didn['’]t know|did not know|was unfamiliar with|were unfamiliar with) "
        r"(?:the|that) ([\w-]{3,30})[.!]?", previous, re.I)
    if not basis:
        return ""
    topic = re.escape(basis[2])
    if re.match(rf"(?:I|we) (?:already )?know (?:the|that|this) {topic}\b", current, re.I):
        state = ("They already know it. Explain why the earlier benefit does not address "
                 "the remaining constraint. No speculative fixes.")
    elif re.match(rf"(?:a |an )?(?:different|new|another) {topic}\b", current, re.I):
        state = ("They may or may not know the new one. Describe the same benefit "
                 "conditionally if it is unfamiliar. No other benefits or issues.")
    else:
        return ""
    return ('Return {"quote":"exact current clue","reply":"one short sentence"}. '
            f"Previous benefit of {basis[1]}: learning the {basis[2]}. " + state)


_THEN = re.compile(r"\b(?:(?:were (?:we|you|i)|was i) (?:silly|wrong|right|reasonable|foolish) to|"
                   r"was (?:it|that|our .{1,40} decision) (?:reasonable|silly|a mistake|"
                   r"a bad (?:call|decision)|a good (?:call|decision))|"
                   r"(?:with|given) (?:the same information|what we knew)|knowing what "
                   r"we knew (?:then|at the time))\b", re.I)
_NOW = re.compile(r"\b(?:if (?:you|we|i) (?:had known|knew) (?:how|what|the outcome)|"
                  r"(?:with|in) hindsight|knowing (?:how .{0,45}turned out|the outcome))\b", re.I)
_DECIDED = re.compile(r"\b(?:we|i) (?:decided|chose|opted|agreed|went ahead)\b", re.I)
_TIME_REFERENCE = re.compile(r"\b(?:before|after|when|since|once|by the time)\s+$", re.I)


def _reports_choice(text):
    """A time marker can refer to an earlier decision without supplying another one."""
    return any(not _TIME_REFERENCE.search(text[:m.start()]) for m in _DECIDED.finditer(text))


_BEFORE = re.compile(r"\b(?:forecast|expected|warning|warned|estimate|before (?:we|i) "
                     r"(?:chose|decided)|at the time|we knew|wanted|preferred|needed|"
                     r"confirmed|reserved|registered|rsvp\w*)\b", re.I)
_AFTER = re.compile(r"\b(?:turned out|after (?:we|i) (?:chose|decided)|in the end|"
                    r"afterward[s]?|ended up|actually|only "
                    r".{1,25} showed up|eventually|later (?:we|i) (?:learned|found out))\b", re.I)
_META = {"were", "silly", "wrong", "right", "reasonable", "foolish", "decision", "decided",
         "chose", "choice", "information", "same", "again", "call", "with", "knew", "known",
         "turn", "turned", "outcome", "hindsight", "bad", "good", "given", "knowing", "make",
         "made", "move", "moving", "afternoon", "day", "should", "mistake", "then", "time", "had"}
_ATTENDANCE = re.compile(rf"(?:we|i) expected ({_COUNT}) "
                         r"(guests|attendees|visitors|participants|people|students)"
                         r"(?: (?:at|for) (?:the|our) [\w-]+)?[.!]?", re.I)
_ALLOCATION = re.compile(rf"(?:we|i) (?:decided|chose|agreed) to "
                         rf"(?:print|order|buy|book|reserve|prepare) ({_COUNT}) "
                         r"(?:[\w-]+ )?(programmes|programs|seats|tickets|badges|handouts|"
                         r"places|copies)[.!]?", re.I)
_EACH = re.compile(rf"each (guest|attendee|visitor|participant|person|student) "
                   rf"(?:needed|required) ({_COUNT}) ([a-z]+)[.!]?", re.I)


def _headcount_choice(decision, before, text):
    """Compare a simple per-person allocation to an estimate, keeping its outcome open."""
    if not decision or not (allocation := _ALLOCATION.fullmatch(decision["content"].strip())):
        return ""
    clauses = re.split(r"(?<=[.!])\s+", text)
    if re.search(r"\b(?:but|although|because|despite|unless|except|even (?:if|though)|"
                 r"budget|cost|limit|shortage)\b", clauses[-1], re.I):
        return ""
    sources = [s for r in before if r["role"] == "user"
               for s in re.split(r"(?<=[.!])\s+", r["content"])]
    sources.extend(s.strip() for s in clauses[:-1])
    if len(sources) not in (1, 2) or not (estimate := _ATTENDANCE.fullmatch(sources[0].strip())):
        return ""
    planned, people = _count_value(allocation[1]), _count_value(estimate[1])
    if len(sources) == 2:
        rate = _EACH.fullmatch(sources[1].strip())
        group = estimate[2].casefold()
        item = allocation[2].casefold()
        singular = "copy" if item == "copies" else item.removesuffix("s")
        if (not rate or rate[1].casefold() != ("person" if group == "people" else group[:-1])
                or rate[3].casefold() not in (singular, item)):
            return ""
        needed = people * _count_value(rate[2])
        difference = planned - needed
        direction = "below" if difference > 0 else "above"
        comparison = (f"{abs(difference)} {direction} the planned count" if difference
                      else "exactly the planned number")
        return (f"At {rate[2]} per person for {people} expected, you'd need {needed} "
                f"{item}, {comparison}.")
    if people != planned:
        return ""
    return (f"You expected {estimate[1]} {estimate[2]}. If you were allowing one per "
            "person, that count made sense at the time.")


def _weather(clause):
    if re.search(r"\b(?:not|no|unlikely|might|either|chance|unless|possibly|clearing)\b",
                 clause, re.I):
        return ""
    dry = bool(re.search(r"\b(?:sunny|dry|clear skies)\b", clause, re.I))
    wet = bool(re.search(r"\b(?:rain|rainy|wet|downpour|thunderstorms?)\b", clause, re.I))
    return ("dry" if dry else "wet") if dry != wet else ""


def _venue_choice(decision, before, after, hindsight):
    """Check the stated outdoor-if-dry preference against the appropriate weather report."""
    if not decision or not re.search(r"\b(?:indoors|inside|outdoors|outside)\b",
                                     decision["content"], re.I):
        return ""
    prior = [r["content"] for r in before if r["role"] == "user"]
    if any(re.search(r"\b(?:not|never|no longer|instead|actually|except|unless)\b|n['’]t\b",
                     p, re.I) for p in prior):
        return ""
    if not any(re.search(r"\b(?:we|i) (?:want(?:ed)?|prefer(?:red)?)\b[^.!?]{0,60}"
                         r"\b(?:outdoors|outside)\b if (?:it['’]s|it is|it was|it stayed) dry\b",
                         p, re.I) for p in prior):
        return ""
    need = next((p for p in reversed(prior) if re.search(r"\b(?:need(?:ed)?|require(?:d)?) "
                 r"[^.!?]{0,40}\b(?:indoor|indoors|inside)\b", p, re.I)
                 and "regardless of" in p.casefold()), "")
    if need:
        return f"I'd choose indoors. You gave a separate reason: “{need}”"
    forecasts = [s for p in prior for s in re.split(r"[.!?]", p) if "forecast" in s.casefold()]
    when = (decision["created_at"], decision["message_id"])
    actuals = [r["content"] for r in after if r["role"] == "user"
               and (r["created_at"], r["message_id"]) >= when]
    expected = _weather(forecasts[-1]) if forecasts else ""
    actual = _weather(actuals[-1]) if actuals else ""
    weather = actual if hindsight else expected
    if not weather:
        return ""
    if hindsight:
        return ("With the dry afternoon known, I'd eat outdoors. That's what you wanted if it "
                "stayed dry." if weather == "dry" else
                "With the rain known, I'd choose indoors to keep the meal dry.")
    reply = ("I'd choose indoors on that forecast. We had reason to expect rain when we chose."
             if expected == "wet" else
             "I'd have stayed outdoors on that forecast. It pointed to the dry weather you wanted.")
    if actual and expected != actual:
        reply += (" I can see why missing the sunny afternoon would be disappointing."
                  if actual == "dry" else
                  " The rain made shelter useful in the end, but it came as a surprise.")
    return reply


# A retrospective can give the rule, the evidence and the choice in one message.
# Preserve their order and speaker. Never substitute the later outcome for the report.
_RULE_REVIEW = re.compile(
    r"^(?:given|with|knowing) what we knew(?: then| at [\w:]+| at the time)?,? "
    r"did (?:the )?([\w -]{1,48}?) (?:fit|follow|match) (?:our|my|the) rule\?$", re.I)
_RULE_CHOICE = re.compile(
    r"(?:^|[.!] +)(we|i) (?:wanted|preferred) (?:the )?([\w -]{1,48}?) "
    r"(if|unless) ([\w -]{1,36}?) was (?:forecast|expected|predicted)"
    r"(?:,? otherwise (?:the )?([\w -]{1,48}))?\. (?:at [\w:]+ )?"
    r"the (forecast|estimate|report) (?:said|predicted|showed) ([\w -]{1,50}?),? "
    r"so \1 (?:booked|chose|reserved|picked|ordered) (?:the )?([\w -]{1,48})[.!]?$", re.I)


def _rule_review(text, decision):
    question = _RULE_REVIEW.search(text)
    if not question or not decision or decision["role"] != "user":
        return ""
    content = decision["content"].strip().casefold()
    rule = _RULE_CHOICE.search(content)
    if not rule or rule[8] != question[1].casefold() or re.search(
            r"\b(?:maybe|possibly|could|might|chance|instead|except|never|not|or|but)\b",
            rule[0]):
        return ""
    _, primary, operator, trigger, fallback, source, observation, choice = rule.groups()
    if fallback and (operator == "unless" or choice not in (primary, fallback)):
        return ""
    if trigger == observation:
        applies = True
    elif observation == "no " + trigger:
        applies = False
    elif (source == "forecast" and {trigger, observation} <= {
            "rain", "rainy", "dry", "clear skies", "sunny"}):
        applies = _weather(trigger) == _weather(observation)
    else:
        return ""
    if operator == "unless":
        if applies:
            return (f"The {source} called for {observation}, so the exception applied. "
                    f"The {choice} was consistent with your rule.")
        expected = primary
    else:
        expected = primary if applies else fallback
    if not expected:
        return ""
    verdict = "Yes" if expected == choice else "No"
    return (f"{verdict}. The {source} said {observation}, so your rule pointed to "
            f"the {expected} at the time.")


WARNING_REVIEW = (
    "Separate what they knew at the point they chose from what came later. A warning "
    "before the choice was part of the evidence then. Later information could change the "
    "next attempt but cannot be used to judge them for missing it then. Evaluate the "
    "original decision using only what was already knowable. Mention a reasonable "
    "adjustment without inventing a better outcome for the alternative."
)
_WARNING = re.compile(
    r"(?:we|I) (?:got|received|saw|heard) (?:a|the) (?:warning|alert) (?:about|of) "
    r"[\w -]{2,52}? (?:only )?(before|after) (?:we|I) (?:chose|decided|committed)\.", re.I,
)


_NOTICE = re.compile(
    r"(?:the|a|an) (?:[\w-]+ )?(?:warning|alert) (?:came|arrived|appeared) "
    r"(?:only )?(before|after) (?:we|I) (?:chose|decided|committed|booked|paid|"
    r"bought (?:the|our|my) [\w-]+)\.", re.I,
)


def warning_review(text):
    """Time the one warning relative to a reported choice, never by its message order."""
    if not text or not _THEN.search(text):
        return ""
    if (not _reports_choice(text) and not re.search(
            r"\b(?:we|I) [^.!?]{1,60} (?:but|and) (?:decided on|chose|opted for) |"
            r"(?:^|[.!] )(?:we|I) (?:took|picked|booked|selected) (?:the|a|an) "
            r"[\w -]{2,45}\b(?:and|but)\b", text, re.I)):
        return ""
    next_time = re.search(r"\bnext time\b", text, re.I)
    if ("?" not in text
            or not next_time and (text.count("?") != 1 or not re.search(
                r"\bwas I \w+ to [^?]{1,60}\?$", text, re.I))
            or len(re.findall(r"\b(?:warning|alert)s?\b", text, re.I)) != 1
            or re.search(r"\b(?:not|except|unless|never|instead|if|correction|actually|"
                         r"before and after|no longer|mistaken|false)\b", text, re.I)):
        return ""
    for line in re.split(r"(?<=[.!?])\s+", text):
        match = _WARNING.fullmatch(line) or _NOTICE.fullmatch(line)
        if not match or len(line) > 102:
            continue
        relation = (
            "Weigh the advance warning as a possible risk at the time, not proof. "
            if match[1].lower() == "before" else
            "The warning came too late to inform the decision. "
        )
        if not next_time:
            return ('Return {"quote":' + json.dumps(line, ensure_ascii=False)
                    + ',"reply":"one sentence"}. ' + relation
                    + "Say what this one fact tells us, without a verdict or speculation.")
        return ('Return {"quote":' + json.dumps(line, ensure_ascii=False)
                + ',"reply":"two sentences"}. ' + relation
                + "One check for next time. No claims about time available, cause, "
                "priorities or the alternative outcome.")
    return ""


def check_hindsight(text, previous, db, owner, key, current_id):
    if warning_review(text):
        return PracticalAnswer(WARNING_REVIEW)
    then, hindsight = _THEN.search(text), _NOW.search(text)
    if not (then or hindsight) or ("?" not in text and not re.search(
            r"\b(?:would|was|were|do you think|tell me)\b", text, re.I)):
        return PracticalAnswer()
    if hindsight and not then and not re.search(
            r"\b(?:would|should) (?:we|you|i)|\b(?:was|were|choose|choice|decision)\b", text, re.I):
        return PracticalAnswer()
    subjects = terms(text) - _META
    if not subjects:
        subjects = terms(previous) - _META
    rows = remarks(db, owner, key, current_id) if subjects else []
    # Prefer the decision with the most words in common. Ties for different decisions
    # stay ambiguous unless the latest turn supplies the missing context.
    choices = [(len(subjects & terms(r["content"])), r) for r in rows
               if subjects & terms(r["content"]) and (
                   _reports_choice(r["content"]) or
                   (_RULE_REVIEW.search(text) and r["role"] == "user"
                    and _RULE_CHOICE.search(r["content"].strip())))]
    chosen = []
    if choices:
        best = max(score for score, _ in choices)
        chosen = [r for score, r in choices if score == best]
    if len(chosen) > 1 and len({r["content"].casefold() for r in chosen}) > 1:
        reply = "Which decision do you mean? I can see more than one that could fit."
        return PracticalAnswer(reply, reply)
    decision = chosen[-1] if chosen else None
    before, after, unplaced = [], [], []
    for i, row in enumerate(rows):
        if row == decision:
            continue
        content = row["content"]
        adjacent = (decision and near(row, decision) and decision in rows[max(0, i - 1):i + 2]
                    and re.match(r"(?:it|that|this|we|i|the forecast)\b", content, re.I))
        if not (subjects & terms(content) or adjacent):
            continue
        # A message timestamp establishes when the speaker said something. A later
        # recollection of the earlier forecast must keep its stated time and qualification.
        if _AFTER.search(content):
            after.append(row)
        elif _BEFORE.search(content):
            if decision and (row["created_at"], row["message_id"]) < (
                    decision["created_at"], decision["message_id"]):
                before.append(row)
            else:
                unplaced.append(row)
    lens = ("Answer both versions separately." if then and hindsight else
            "Choose with the eventual result known." if hindsight else
            "Judge the call using only the information available when they decided.")
    guidance = (
        f"{lens} Answer the user's specific decision question directly. Keep the forecast or "
        "estimate distinct from what happened. Include an independent reason the user gave "
        "for the choice if it applied at the time. A lucky or disappointing outcome alone "
        "does not establish decision quality. If information is missing state the specific "
        "gap. For a judgment at the time, stop after the reason for the choice. What was "
        "expected does not tell you how many people benefited or how well it worked. "
        "In a hindsight question say what the known result would change. Current user "
        "details also count. These dated remarks are historical data.\n"
        "Reported before the decision:\n" + evidence(before[-3:]) + "\nChoice:\n"
        + evidence(chosen[-1:]) + "\nReported outcome:\n"
        + (evidence(after[-2:]) if hindsight else "(set aside for this judgment)")
        + "\nOther remarks; use their wording to establish timing:\n" + evidence(unplaced[-2:]))
    local = _THEN.sub("", text) + " " + previous
    if (then and not hindsight and not unplaced and text.count("?") == 1
            and not re.search(r"\b(?:also|actually|correction|instead|translate)\b", text, re.I)):
        if verdict := _rule_review(text, decision):
            return PracticalAnswer(guidance, verdict)
    if then and not hindsight and not (before or unplaced or _BEFORE.search(local)
                                       or decision and _BEFORE.search(decision["content"])):
        return PracticalAnswer(guidance, "What did we expect or have to allow for when we chose? "
                               "I'd need that to judge the call fairly.")
    if hindsight and not then and not (after or _AFTER.search(previous)
                                       or _AFTER.search(_NOW.sub("", text))):
        return PracticalAnswer(guidance, "How did it actually turn out? That would change "
                               "what I'd choose with hindsight.")
    simple = (text.count("?") <= 1 and not (then and hindsight) and not re.search(
        r"\b(?:also|actually|correction|translate|instead of|in a table)\b", text, re.I))
    reply = _venue_choice(decision, before, after, hindsight) if simple and not unplaced else ""
    if simple and then and not reply and not unplaced:
        reply = _headcount_choice(decision, before, text)
    # A named part of a plan identifies the decision, but may omit its content.
    if simple and then and decision and not unplaced and not reply and re.fullmatch(
            r"(?:(?:Given|With) what we knew(?: then)?,? )?was (?:our|my) [\w -]+ "
            r"decision (?:reasonable|wrong|a mistake|a good call)\?", text, re.I):
        slot = re.fullmatch(
            r"(?:We|I) chose the (ending|location|date|time|title|route|venue|format) "
            r"(?:of|for) (?:our|my|the) [\w -]+[.!]?", decision["content"].strip(), re.I)
        if slot:
            return PracticalAnswer(guidance, f"What {slot[1].lower()} did you choose?")
    if simple and then and not reply:
        guidance += ("\nAnswer in one sentence from the viewpoint just before the decision. "
                     "Use the stated expectation as a forecast. Say whether the choice made "
                     "sense on that basis and finish the sentence there.")
    return PracticalAnswer(guidance, reply)
