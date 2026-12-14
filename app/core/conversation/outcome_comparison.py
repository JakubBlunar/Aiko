"""Turn-local comparisons of reported output and observed opportunities."""
import re
from fractions import Fraction
from dataclasses import dataclass

from app.core.conversation.practical_answer import PracticalAnswer


_WORD_NUMBERS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                 "fourteen fifteen sixteen seventeen eighteen nineteen twenty").split()
_COUNT = r"(?:\d{1,6}|" + "|".join(_WORD_NUMBERS) + ")"
_OPPORTUNITIES = r"(?:sessions?|attempts?|tries|try|shifts?|runs?|visits?|days?|rounds?)"
_UNIT = re.compile(rf"\b{_OPPORTUNITIES}\b", re.I)
_COMPARE = re.compile(
    r"\b(?:when (?:did|was|were)|which|where (?:did|was)|more likely|higher (?:rate|average)|"
    r"compare|how often|does (?:this|that) (?:prove|mean|show)|did .+ make me)\b", re.I,
)
_METRIC = re.compile(
    r"\b(?:more|average|total|rate|likely|often|faster|better|throughput|chance|chances|"
    r"frequency|probability|success)\b", re.I,
)
_PERIOD = r"(?:mornings|evenings|afternoons|weekends|weekdays)"
_PAIR = re.compile(
    rf"\b(?P<a>{_COUNT})\s+(?P<item>[a-z]+)\s+(?:in|over|across|from)\s+"
    rf"(?:(?P<na>{_COUNT})\s+(?P<first>[a-z]+)\s+(?P<unit_a>{_OPPORTUNITIES})"
    rf"|the (?P<period_a>{_PERIOD}))\s*,?\s*"
    rf"(?:and|versus|vs\.?)\s+(?P<b>{_COUNT})(?:\s+(?P=item))?\s+"
    rf"(?:in|over|across|from)\s+(?:(?P<nb>{_COUNT})\s+(?P<second>[a-z]+)\s+"
    rf"(?P<unit_b>{_OPPORTUNITIES})|the (?P<period_b>{_PERIOD}))\b", re.I,
)
_LABELLED = re.compile(rf"([a-z]+):\s*({_COUNT}) ([a-z]+) (?:in|over|across) "
                       rf"({_COUNT}) ({_OPPORTUNITIES})")
_SPOKEN_GROUP = re.compile(
    rf"(?:in|over|across) (?P<count>{_COUNT}) (?P<label>[a-z]+) (?P<unit>{_OPPORTUNITIES}),? "
    rf"i (?P<verb>finished|completed|made|produced) (?P<outputs>{_COUNT}) (?P<item>[a-z]+)"
)
_GUIDE = (
    "Answer each comparison the user actually asked for. For total output compare counts. "
    "For output per opportunity divide each output count by its own opportunity count. "
    "For the chance of finishing at least one, divide opportunities with a finish by all "
    "opportunities for that group. Output counts can serve as successful-opportunity counts "
    "only if at most one output was possible per opportunity. Prefer explicit counts of "
    "successful opportunities when supplied. Preserve ties. A missing denominator is unknown "
    "and zero opportunities gives an undefined rate. Give whatever comparison can be answered "
    "and identify the specific missing count. Keep observed differences separate from causes."
)


def _count(value):
    return int(value) if value.isdecimal() else _WORD_NUMBERS.index(value.lower())


def _singular(word):
    if word == "tries":
        return "try"
    if word.endswith(("ches", "shes", "xes")):
        return word[:-2]
    return word.removesuffix("s")


def _plural_unit(word):
    return "tries" if word in ("try", "tries") else _singular(word) + "s"


@dataclass
class Observation:
    label: str
    outputs: int
    opportunities: int | None
    successes: int | None = None
    multiple_required: bool = False

    @property
    def max_successes(self):
        # If at least one opportunity produced multiple outputs, those
        # outputs cannot all belong to different opportunities.
        maximum = self.outputs - int(self.multiple_required)
        return min(maximum, self.opportunities) if self.opportunities is not None else maximum


def _observations(pair, conditions):
    a = Observation(pair["first"], _count(pair["a"]),
                    _count(pair["na"]) if pair["na"] else None)
    b = Observation(pair["second"], _count(pair["b"]),
                    _count(pair["nb"]) if pair["nb"] else None)
    if a.label == b.label:
        return None
    item, unit = _singular(pair["item"]), _singular(pair["unit"])
    limit = ""
    for condition in conditions:
        if re.fullmatch(rf"each {unit} (?:produced|had) at most one {item}"
                        rf"|at most one {item} per {unit}", condition):
            if limit == "multiple":
                return None
            limit = "binary"
            continue
        if re.fullmatch(rf"some {pair['unit']} (?:produced|had) (?:several|multiple) "
                        rf"{pair['item']}", condition):
            if limit == "binary":
                return None
            limit = "multiple"
            continue
        if any(g.opportunities is None and condition == f"i didn't count {g.label} {pair['unit']}"
               for g in (a, b)):
            continue
        success = re.fullmatch(rf"in the (\w+) ({_COUNT}) {pair['unit']} had a finish", condition)
        if not success:
            return None
        group = next((g for g in (a, b) if success[1] in (g.label, g.label + "s")), None)
        if group is None or group.successes is not None:
            return None
        group.successes = _count(success[2])
    for group in (a, b):
        if limit == "binary":
            if group.successes not in (None, group.outputs):
                return None
            group.successes = group.outputs
        if group.outputs <= 1 and group.successes is None:
            group.successes = group.outputs
        if group.opportunities == 0 and group.outputs:
            return None
        if group.successes is not None and (group.successes > group.max_successes
                                            or group.successes == 0 < group.outputs):
            return None
        if group.opportunities == 1 and group.outputs:
            group.successes = 1
    if limit == "multiple":
        possible = [g for g in (a, b) if g.successes != g.outputs]
        if not possible:
            return None
        if len(possible) == 1:
            # Only this group can account for the reported extra output.
            group = possible[0]
            group.multiple_required = True
            if group.outputs == 2:
                group.successes = 1
    return a, b


def _metric(question, item, unit):
    verb = r"(?:finish|complete|make|produce)"
    if re.fullmatch(rf"which (?:group|period) averaged more {item} per hour"
                    rf"|what about {item} per hour", question):
        return "hourly"
    if re.fullmatch(rf"(?:when|where) did i {verb} more(?: {item})?(?: in total)?"
                    rf"|which (?:group|period) (?:had|produced) more {item} in total", question):
        return "total"
    if re.fullmatch(rf"(?:when|where) did i {verb} more {item} per {unit}"
                    rf"|which had (?:the )?higher (?:average number of {item} per {unit}"
                    rf"|throughput)|which (?:group|period) averaged more {item} per {unit}"
                    rf"|what about {item} per {unit}",
                    question):
        return "throughput"
    if re.fullmatch(rf"(?:when|where) was i more likely to {verb} (?:one|at least one"
                    rf"|(?:a|one|at least one) {_singular(item)})"
                    rf"|which {_plural_unit(unit)} had (?:the )?higher chance of "
                    rf"(?:finishing|completing|making|producing) at least one {_singular(item)}",
                    question):
        return "likelihood"
    return ""


def _bounded_likelihood(groups, unit):
    """Compare every possible distribution of finishes, without assuming independence."""
    ranges, details, missing = [], [], []
    for group in groups:
        count = group.opportunities
        if not count:
            return None
        if group.successes is None:
            # At least one opportunity contributed, but all output could be
            # concentrated in it. Zero and one output are already resolved.
            low, high = 1, group.max_successes
            missing.append(f"the number of {group.label} {unit} with a finish")
            amount = f"{low} to {high} of {count}"
        else:
            low = high = group.successes
            amount = f"{low}/{count}"
        ranges.append((Fraction(low, count), Fraction(high, count)))
        noun = _singular(unit) if count == 1 else unit
        details.append(f"{amount} {group.label} {noun}")
    if not missing:
        return None

    def bound(index, *, lower):
        group = groups[index]
        if group.successes is not None:
            return details[index]
        amount = "at least 1" if lower else f"at most {group.max_successes}"
        return f"{amount} of {group.opportunities} {group.label} {unit}"

    for i, other in ((0, 1), (1, 0)):
        if ranges[i][0] > ranges[other][1]:
            return (f"The share of {unit} with a finish was higher for {groups[i].label} "
                    f"{unit} ({bound(i, lower=True)} versus {bound(other, lower=False)}).")
    evidence = "You had a finish in " + " versus ".join(details) + "."
    reason = "Either group could be ahead."
    for i, other in ((0, 1), (1, 0)):
        if ranges[i][1] == ranges[other][0]:
            reason = f"A tie is possible, but {groups[i].label} {unit} can't be ahead."
            break
    return f"{evidence} {reason} I'd need " + " and ".join(missing) + "."


def _rate_text(rate):
    # Preserve exact thirds etc. and use a decimal when it terminates briefly.
    return (f"{float(rate):.3f}".rstrip("0").rstrip(".")
            if 1000 % rate.denominator == 0 else str(rate))


def _comparison(groups, metric, item, unit):
    if metric == "likelihood" and (answer := _bounded_likelihood(groups, unit)):
        return answer
    values, details, unknown, empty = [], [], [], []
    for group in groups:
        if metric == "total":
            values.append(group.outputs)
            details.append(f"{group.outputs} {item} in {group.label} {unit}")
            continue
        n = group.outputs if metric == "throughput" else group.successes
        d = group.opportunities
        if d == 0:
            empty.append(f"There were no {group.label} {unit} to calculate a rate from.")
        elif d is None or n is None:
            if d is None:
                unknown.append(f"the number of {group.label} {unit}")
            if n is None:
                unknown.append(f"the number of {group.label} {unit} with a finish")
        else:
            rate = Fraction(n, d)
            values.append(rate)
            if metric == "throughput":
                details.append(f"{_rate_text(rate)} {item} per {group.label} {_singular(unit)}")
            else:
                noun = _singular(unit) if d == 1 else unit
                details.append(f"{n}/{d} {group.label} {noun} with a finish")
    if unknown or empty:
        known = ["You recorded " + details[0] + "."] if details else []
        if unknown:
            known.append("To calculate both rates, I'd need " + " and ".join(unknown) + ".")
        return " ".join(known + empty)
    subject = {"total": "Your total output", "throughput": f"Your average per {_singular(unit)}",
               "likelihood": f"The share of {unit} with a finish"}[metric]
    if values[0] == values[1]:
        verdict = "was tied"
    else:
        winner = groups[0] if values[0] > values[1] else groups[1]
        verdict = f"was higher for {winner.label} {unit}"
    return f"{subject} {verdict} (" + " versus ".join(details) + ")."


def _read_pair(parts):
    claim = re.sub(r"^i (?:finished|completed|made|produced) ", "", parts[0].rstrip("."))
    if len(parts) >= 2:
        left, right = (_SPOKEN_GROUP.fullmatch(s.rstrip(".")) for s in parts[:2])
        if (left and right and left["verb"] == right["verb"] and left["label"] != right["label"]
                and _plural_unit(left["unit"]) == _plural_unit(right["unit"])):
            pair = {"first": left["label"], "a": left["outputs"], "na": left["count"],
                    "second": right["label"], "b": right["outputs"], "nb": right["count"],
                    "unit": _plural_unit(left["unit"]), "item": left["item"]}
            if _singular(left["item"]) != _singular(right["item"]):
                pair["other_item"] = right["item"]
            return pair, parts[2:]
    match = _PAIR.fullmatch(claim)
    if match:
        pair = match.groupdict()
        units = {_plural_unit(u) for u in (pair["unit_a"], pair["unit_b"]) if u}
        if len(units) != 1:
            return None, parts
        pair["unit"] = units.pop()
        pair["first"] = pair["first"] or pair["period_a"][:-1]
        pair["second"] = pair["second"] or pair["period_b"][:-1]
        return pair, parts[1:]
    if len(parts) < 2:
        return None, parts
    left, right = (_LABELLED.fullmatch(s.rstrip(".")) for s in parts[:2])
    if (not left or not right or left[3] != right[3]
            or _plural_unit(left[5]) != _plural_unit(right[5])):
        return None, parts
    pair = {"first": left[1], "a": left[2], "item": left[3], "na": left[4],
            "unit": _plural_unit(left[5]),
            "second": right[1], "b": right[2], "nb": right[4]}
    return pair, parts[2:]


def _different_outputs(pair, questions):
    # A count in a different category neither supplies the requested count nor makes it zero.
    if not (_count(pair["na"]) and _count(pair["nb"])):
        return ""
    unit = _singular(pair["unit"])
    for wanted, count, opportunities, label, other, other_label in (
        (pair["item"], pair["a"], pair["na"], pair["first"], pair["other_item"], pair["second"]),
        (pair["other_item"], pair["b"], pair["nb"], pair["second"], pair["item"], pair["first"]),
    ):
        if not questions or not all(q.endswith("?") and wanted in q[:-1].split()
                                    for q in questions):
            continue
        metrics = {_metric(q[:-1], wanted, unit) for q in questions}
        if metrics <= {"throughput", "total"}:
            known = f"You reported {_count(count)} {wanted} across {_count(opportunities)} {label}"
            average = _rate_text(Fraction(_count(count), _count(opportunities)))
            detail = f", averaging {average} per {unit}" if "throughput" in metrics else ""
            return (f"{known} {unit if _count(opportunities) == 1 else pair['unit']}{detail}. "
                    f"The {other_label} count was for {other}. How many {wanted} "
                    f"were there in the {other_label} {pair['unit']}?")
    return ""


def _hourly_comparison(pair, conditions):
    """Only explicit elapsed hours establish an hourly rate."""
    data = {pair["first"]: (pair["a"], pair["na"]), pair["second"]: (pair["b"], pair["nb"])}
    if len(data) != 2 or any(n is not None and not _count(n) for _, n in data.values()):
        return ""
    rates = {}
    duration = rf"({_COUNT}) (hours?|minutes?)(?: (?:and )?({_COUNT}) minutes?)?"
    for line in conditions:
        total = re.fullmatch(rf"the (\w+) {pair['unit']} took {duration} in total", line)
        each = re.fullmatch(rf"each (\w+) {_singular(pair['unit'])} took {duration}", line)
        fact = total or each
        if not fact or fact[1] not in data or fact[1] in rates:
            return ""
        outputs, count = data[fact[1]]
        if each and count is None:
            return ""
        hours = fact[3].startswith("hour")
        if fact[4] and (not hours or _count(fact[4]) >= 60):
            return ""
        minutes = _count(fact[2]) * (60 if hours else 1)
        if fact[4]:
            minutes += _count(fact[4])
        elapsed = minutes * (_count(count) if each else 1)
        if not elapsed:
            return ""
        rates[fact[1]] = Fraction(_count(outputs) * 60, elapsed)
    if not rates:
        return f"How many hours did you spend on each group of {pair['unit']}?"
    details = []
    for label, rate in rates.items():
        noun = _singular(pair["item"]) if rate == 1 else pair["item"]
        details.append(f"{_rate_text(rate)} {noun} per hour for {label} {pair['unit']}")
    missing = data.keys() - rates.keys()
    if missing:
        return details[0] + f". How many hours did the {next(iter(missing))} {pair['unit']} take?"
    winner = max(rates, key=rates.get)
    verdict = ("The hourly rates were tied" if len(set(rates.values())) == 1
               else f"The hourly rate was higher for the {winner} {pair['unit']}")
    return f"{verdict} ({' versus '.join(details)})."


def check_outcomes(text, previous=""):
    if not text or not ((_COMPARE.search(text) and _METRIC.search(text)) or re.search(
            rf"\bwhat about [a-z]+ per (?:{_OPPORTUNITIES}|hour)\?", text, re.I)):
        return PracticalAnswer()
    current_parts = re.split(r"(?<=[.!?])\s+|\n+", text.lower().strip())
    questions = [s for s in current_parts if s.endswith("?")]
    if questions and not any(re.search(
            r"\b(?:finish|complete|make|produce|produced|total|average|averaged|rates?|"
            r"likely|per|faster|throughput|chance|success|probability)\b", q, re.I)
            for q in questions):
        return PracticalAnswer()
    source = text
    followup = len(text.split()) <= 20
    if (previous and len(current_parts) >= 2
            and _SPOKEN_GROUP.fullmatch(current_parts[0].removesuffix("."))
            and not _SPOKEN_GROUP.fullmatch(current_parts[1].removesuffix("."))
            and _SPOKEN_GROUP.fullmatch(previous.lower().strip().removesuffix("."))):
        # A complete observation from each turn. No search back past intervening user turns.
        source = previous + "\n" + text
    elif followup and not _PAIR.search(text) and previous:
        # Only an actual follow-up about the reported item can borrow the counts.
        prior_parts = re.split(r"(?<=[.!?])\s+", previous.lower().strip())
        prior, _ = _read_pair(prior_parts)
        if prior and any(_metric(text.lower().strip().rstrip("?"), item, _singular(prior["unit"]))
                         for item in (prior["item"], prior.get("other_item", prior["item"]))):
            while prior_parts and prior_parts[-1].endswith("?"):
                prior_parts.pop()
            source = " ".join(prior_parts) + "\n" + text
    if not _UNIT.search(source) or len(re.findall(rf"\b{_COUNT}\b", source, re.I)) < 2:
        return PracticalAnswer()
    guide = PracticalAnswer("Comparing observed outcomes. " + _GUIDE)
    parts = re.split(r"(?<=[.!?])\s+|\n+", source.lower().replace("’", "'").strip())
    pair, remaining = _read_pair(parts)
    if not pair or not parts[-1].endswith("?"):
        return guide
    if "other_item" in pair:
        return PracticalAnswer(guide.guidance, _different_outputs(pair, remaining))
    conditions = []
    metrics = []
    for part in remaining:
        if part.endswith("?"):
            metric = _metric(part[:-1], pair["item"], _singular(pair["unit"]))
            if re.fullmatch(
                    rf"does (?:this|that) prove working (?:{pair['first']}|{pair['second']}) "
                    r"made me faster\?", part):
                metric = "cause"
            if not metric:
                return guide
            if metric not in metrics:
                metrics.append(metric)
        elif metrics:
            return guide
        else:
            conditions.append(part.rstrip("."))
    if "hourly" in metrics:
        return PracticalAnswer(guide.guidance, _hourly_comparison(pair, conditions)
                               if metrics == ["hourly"] else "")
    groups = _observations(pair, conditions)
    if not groups:
        return guide
    answers = []
    for metric in metrics:
        if metric == "cause":
            answers.append("These observations alone can't establish what caused the difference. "
                           "Comparing speed would also require time spent.")
            metric = "throughput"
        answers.append(_comparison(groups, metric, pair["item"], pair["unit"]))
    reply = " ".join(answers)
    return PracticalAnswer(guide.guidance, reply)
