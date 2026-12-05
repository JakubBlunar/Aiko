"""Clock arithmetic for a choice with a stated by-time and two same-period readings."""
import re
from dataclasses import dataclass


_HOURS = "one two three four five six seven eight nine ten eleven twelve".split()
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
