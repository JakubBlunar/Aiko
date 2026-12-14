"""Small comparisons for choices with an explicit requirement."""
import re
from dataclasses import dataclass

from app.core.conversation.practical_answer import PracticalAnswer


_HOURS = "one two three four five six seven eight nine ten eleven twelve".split()
_TEENS = "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
_COUNTS = {word: n for n, word in enumerate(["zero", *_HOURS, *_TEENS])}
_COUNTS.update({"fifty": 50, "a hundred": 100})
_NUMBER = r"(?:\d{1,6}|" + "|".join(_COUNTS) + ")"
COUNT_CUTOFF = re.compile(
    rf"\b(?P<limit>{_NUMBER}) (?P<unit>[a-z]+s) or (?P<side>fewer|more)\b", re.I)
_RULE = re.compile(
    r"(?:(?P<count>[^.!?]+)[.!]\s+)?I(?: prefer|(?: would|['’]d) (?:prefer|rather|choose)) "
    rf"(?P<yes>[\w -]+?) for (?P<cutoff>{COUNT_CUTOFF.pattern}) "
    r"and (?P<no>[\w -]+?) otherwise[.!] Which (?:option|one) "
    r"(?:should I|would you) (?:choose|pick|use)\?", re.I)
_REPORT = re.compile(
    rf"(?:(?:i|we) (?:have|expect|need)|there are|it['’]s|(?:i|we)['’]re expecting) "
    rf"(?:between (?P<start>{_NUMBER}) and |(?P<low>{_NUMBER})(?: to |[-–]))?"
    rf"(?P<high>{_NUMBER}) (?P<unit>[a-z]+s)(?: now)?[.!]?", re.I)


def _quantity(text):
    return int(text) if text.isdecimal() else _COUNTS[text.casefold()]


def _address(option):
    return re.sub(r"\bmy\b", "your", option, flags=re.I)


def _conditional_choice(rule):
    return PracticalAnswer(
        "The count is unresolved. Keep both choices open.",
        f"For {rule['cutoff']}, {_address(rule['yes'])}. Otherwise, {_address(rule['no'])}.")


def check_count_choice(choice, previous, prior_assistant=""):
    """Spend a question only if the stated range can change the recommendation."""
    if not choice:
        return PracticalAnswer()
    answer = re.fullmatch(
        rf"(?P<side>yes|no|I don['’]t know(?: yet)?|not sure)|"
        rf"(?P<number>{_NUMBER})(?: (?P<unit>[a-z]+s))?", choice.strip().rstrip(".!"), re.I)
    request = previous if answer else choice
    if not request or not COUNT_CUTOFF.search(request):
        return PracticalAnswer()
    # A later qualification or a second requirement can change the choice.
    rule = _RULE.fullmatch(request.strip())
    if not rule or re.search(r"\b(?:if|unless|except|not|but|only)\b", request, re.I):
        return PracticalAnswer()
    if any(re.search(r"\b(?:me|mine|your|you|our|us|we|i)\b", rule[k], re.I)
           for k in ("yes", "no")):
        return PracticalAnswer()
    unit, side = rule["unit"], rule["side"]
    limit = _quantity(rule["limit"])
    split = f"Are there {limit} {unit} or {side}?"
    fewer = side.casefold() == "fewer"
    if answer:
        # A yes/no resolves the side, not the exact count. Never bind a
        # short answer to a different or intervening question.
        if prior_assistant.strip() != split:
            return PracticalAnswer()
        if answer["number"]:
            if answer["unit"] and answer["unit"].casefold() != unit.casefold():
                return PracticalAnswer()
            number = _quantity(answer["number"])
            meets = number <= limit if fewer else number >= limit
        elif answer["side"].lower() in ("yes", "no"):
            meets = answer["side"].lower() == "yes"
        else:
            return _conditional_choice(rule)
        pick = _address(rule["yes"] if meets else rule["no"])
        return PracticalAnswer("Use the answered cutoff.", f"{pick[0].upper()}{pick[1:]}, then.")
    if rule["yes"].casefold() == rule["no"].casefold():
        return PracticalAnswer(f"Both branches select '{rule['yes']}'. No count is needed.")
    source = (rule["count"] or previous).strip()
    correction = re.fullmatch(r"[^.!?]+[.!]\s+actually,?\s+(.+)", source, re.I)
    if correction:
        source = correction[1]
    unavailable = re.fullmatch(
        r"([^.!?]+)[.!]\s+(?:I|we) (?:won['’]t|will not|can['’]t) know "
        r"(?:more|for sure|the (?:exact|final) count)(?: until [^.!?]+)?[.!]?", source, re.I)
    if unavailable:
        source = unavailable[1]
    count = _REPORT.fullmatch(source)
    if not count:
        return PracticalAnswer()
    if count["unit"].casefold() != unit.casefold():
        if unavailable or correction:
            return PracticalAnswer()
        return PracticalAnswer("Don't infer the required count from another unit.", split)
    high = _quantity(count["high"])
    low = _quantity(count["start"] or count["low"] or count["high"])
    if low > high:
        return PracticalAnswer()
    if fewer:
        meets, misses = high <= limit, low > limit
    else:
        meets, misses = low >= limit, high < limit
    if not (meets or misses):
        if unavailable:
            return _conditional_choice(rule)
        return PracticalAnswer("Only which side of the cutoff applies is missing.", split)
    pick = rule["yes"] if meets else rule["no"]
    return PracticalAnswer(
        f"For the entire reported count ({source}), their rule '{rule['cutoff']}' "
        f"selects '{pick}'. Answer in one short sentence with the number range and "
        "your recommendation. Nothing about the options beyond the rule.")


_READING = re.compile(r"(?<![\w:])(?:[01]?\d|2[0-3]):[0-5]\d(?![\w:])")
_BOUND = re.compile(
    r"\bby\s+(?:(half past)\s+)?(" + _READING.pattern + "|" + "|".join(_HOURS) + r")\b", re.I,
)
_ARRIVAL = re.compile(r"(?:\bgets? in|\barrives?|\bis ready|\bfinishes?) at $", re.I)
_BY_REQUIREMENT = re.compile(
    r"(?:I|we) (?:need|have) to (?:arrive|be there|finish|be ready) $", re.I,
)
_PERIOD_CHANGE = re.compile(
    r"\b(?:[ap]\.?m\b|overnight|midnight|noon|tomorrow|yesterday|next day|time zones?|"
    r"morning|afternoon|evening|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
    re.I,
)


@dataclass(frozen=True)
class ByTime:
    source: str
    fits: tuple[str, ...]


def only_arrival_goal(choice: str, earlier: list[str]) -> bool:
    """Two arrival readings and only a stated wish to make the named event."""
    conditional = re.search(
        r"\bas long as I(?:'|’)m there in time for (?:the )?([\w -]+)[.!]\s*Which\b",
        choice, re.I,
    )
    readings = list(_READING.finditer(choice))
    if not conditional or len(readings) != 2 or not all(
        _ARRIVAL.search(choice[:r.start()]) for r in readings
    ):
        return False
    # Other clauses may supply a cutoff or say that both qualify. Leave those to the reader.
    if len(re.split(r"[.!?]+\s*", choice.rstrip(".!? "))) != 3 or re.search(
        r"\b(?:by|before|both|either|enough|already|late|early|but|unless)\b", choice, re.I
    ):
        return False
    goal = re.compile(r"I (?:need|want|have) to (?:make it to|be at|attend) (?:the )?"
                      + re.escape(conditional[1]) + r"[.!]?", re.I)
    return all(goal.fullmatch(s.strip()) for s in earlier)


def clock_comparison(choice: str, prior: str) -> ByTime | None:
    """Offer literal inequalities only. The reader decides whether the limit is relevant."""
    bounds = list(_BOUND.finditer(prior))
    readings = list(_READING.finditer(choice))
    if len(bounds) != 1 or len(readings) != 2 or _PERIOD_CHANGE.search(prior + " " + choice):
        return None
    bound = bounds[0]
    occasion = re.fullmatch(r" for (?:the )?([\w -]+)[.!]?", prior[bound.end():].rstrip(), re.I)
    if (not _BY_REQUIREMENT.fullmatch(prior[:bound.start()].lstrip())
            or not occasion or not re.search(r"\b" + re.escape(occasion[1]) + r"\b", choice, re.I)
            or not all(_ARRIVAL.search(choice[:r.start()]) for r in readings)
            or re.search(r"\b(?:not|never|might|maybe|unless|instead|at least|earliest|"
                         r"by|no longer|changed|actually|cancelled)\b|n['’]t",
                         choice, re.I)):
        return None
    stamp = bound[2].lower()
    if stamp in _HOURS:
        limit = (_HOURS.index(stamp) + 1) * 60 + (30 if bound[1] else 0)
    elif bound[1]:
        return None
    else:
        h, m = map(int, stamp.split(":"))
        limit = h * 60 + m
    points = []
    for reading in readings:
        h, m = map(int, reading[0].split(":"))
        points.append(h * 60 + m)
    # Unqualified clock readings cannot resolve a noon/midnight rollover.
    if not all(60 <= value < 720 for value in [limit, *points]) or points[0] == points[1]:
        return None
    return ByTime(bound[0], tuple(r[0] for r, value in zip(readings, points, strict=True)
                                  if value <= limit))
