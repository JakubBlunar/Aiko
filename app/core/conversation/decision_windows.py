"""Small, turn-local comparisons of a decision window and the information available."""
import re

from app.core.conversation.outcome_comparison import _COUNT, _count


WINDOW = (
    "Consider what the timing actually permits. Compare when the missing information "
    "arrives with the last point when a decision can still be reversed. If payment is "
    "involved, separate the risk of losing money after committing from the risk of losing "
    "availability while waiting. A deadline for undoing a choice does not tell you when "
    "the opportunity itself expires. Keep the decision open and stick to the stated terms. "
    "Answer the comparison in two brief sentences."
)
CONTRACT = (
    'Return {"quote":"copy refund deadline","reply":"Compare in two sentences. '
    'Keep both times and both risks."}.'
)


_TIME = re.compile(
    r"(?<![\w:])(?:noon|(?:[1-9]|1[012])(?::[0-5]\d)?\s*[ap]m|"
    r"(?:[01]?\d|2[0-3]):[0-5]\d)\b", re.I,
)
_OTHER_DAY = re.compile(
    r"\b(?:tomorrow|yesterday|next|overnight|midnight|monday|tuesday|wednesday|thursday|"
    r"friday|saturday|sunday|utc|gmt|time zones?)\b", re.I,
)
_REFUND = re.compile(r"\b(?:full refund|fully refundable|refundable) (?:until|before|by) $", re.I)
_NEWS = re.compile(
    r"\b(?:know(?: for sure)?|find out|hear back|get (?:my|the|an?) "
    r"(?:rota|schedule|results?|answer|decision|confirmation|availability)|"
    r"(?:answer|confirmation|result|decision) (?:arrives|comes)) at $", re.I,
)


def minutes(label):
    label = "".join(label.lower().split())
    if label == "noon":
        return 12 * 60
    hour, _, minute = label.removesuffix("am").removesuffix("pm").partition(":")
    hour = int(hour)
    if label.endswith(("am", "pm")):
        hour = hour % 12 + (12 if label.endswith("pm") else 0)
    return 60 * hour + int(minute or 0)


_RISK_ONLY = re.compile(
    r"(?:^|[.!]\s+)(?:is there (?:a|any) (?:downside|risk) to|what (?:do I risk by|"
    r"would I risk by)) (?:reserving|booking|paying)(?: (?:it|for it|a place))? now\?$", re.I,
)


def window_facts(text):
    """Supply facts only if an explicit question links a release cutoff and new information."""
    risk = _RISK_ONLY.search(text)
    if ("?" not in text or "refund" not in text.lower() or _OTHER_DAY.search(text)
            or not risk and not (
                re.search(r"\b(?:wait\w*|compar\w*|options?|worth|should|better)\b", text, re.I)
                and re.search(r"\b(?:sell out|last|limited|taken|someone else)\b", text, re.I))
            or re.search(r"\b(?:non|not|partial\w*|fee|penalty|except|unless|no refund|already|"
                         r"won['’]t know|isn['’]t refundable|can['’]t cancel)\b", text, re.I)):
        return ""
    cutoffs, news, now = [], [], []
    for mark in _TIME.finditer(text):
        prefix = text[max(0, mark.start() - 70):mark.start()]
        if _REFUND.search(prefix):
            cutoffs.append(mark.group())
        elif (_NEWS.search(prefix)
              or (re.search(r"\b(?:I|we)(?:['’]ll| will) (?:hear|learn) at $", prefix, re.I)
                  and re.match(r" (?:whether|if) ", text[mark.end():], re.I))):
            news.append(mark.group())
        elif re.search(r"\b(?:it['’]s|it is|now|time is) $", prefix, re.I):
            now.append(mark.group())
        else:
            return ""
    if len(cutoffs) != 1 or len(news) != 1:
        return ""
    cutoff, update = cutoffs[0], news[0]
    if len(now) > 1 or (now and minutes(now[0]) >= min(minutes(update), minutes(cutoff))):
        return ""
    gap = minutes(cutoff) - minutes(update)
    if not gap:
        return ""
    timeline = (
        f"You'll know at {update}, before the refund cutoff at {cutoff}, "
        "so if you reserve now you can still cancel in time to get your money back."
        if gap > 0 else
        f"You'll know at {update}, after the refund cutoff at {cutoff}, "
        "so holding a reservation until then puts your payment at risk."
    )
    if risk:
        return timeline if direct_comparison(text) and re.search(
            r"\bfull(?:y refundable| refund)\b", text, re.I) else ""
    return timeline + " Waiting avoids paying up front, but you risk losing the spot."


def direct_comparison(text):
    """Keep the two known risks intact for comparisons. Leave advice to Aiko."""
    if (text.count("?") != 1
            or not re.search(r"\b(costs?|deposit|pay|euros?|dollars?|pounds?)\b|[$€£]", text, re.I)
            or re.search(r"\b(?:free|pay later|no charge|nothing|without paying)\b", text, re.I)):
        return False
    return bool(_RISK_ONLY.search(text) or re.search(
        r"(?:^|[.!]\s+)(?:how (?:do|would) (?:reserving|booking|paying)(?: now)? and waiting "
        r"compare|(?:is there a way to|how (?:can|could) I) keep my options open)\?"
        r"(?:\s+just thinking it through\.)?\s*$", text, re.I))


ESTIMATE = (
    "Focus on the one comparison they asked about. Assess each estimate against their "
    "stated time limit. If both would meet it or both would miss it, the difference "
    "between them cannot affect that result. If one would meet it and one would miss it, "
    "the uncertainty matters for this deadline. Do not treat either estimate as certain. "
    "Say what each means for their stated aim without inventing costs, extra steps or new "
    "priorities."
)
ESTIMATE_CONTRACT = (
    "Return {\"quote\":\"copy the time limit from the message\",\"reply\":\"explain just this "
    "comparison in two sentences\"}."
)
_LENGTH = re.compile(rf"(?<![\w.-])({_COUNT}) (minutes?|hours?|seconds?)\b", re.I)
_ESTIMATES = re.compile(
    r"\b(?:matter|make (?:a|any) difference|worth (?:checking|finding out)|need to know)\b",
    re.I,
)


def estimate_facts(text):
    """Compare two explicit alternatives on the same axis against one upper limit."""
    question = re.split(r"(?<=[.!])\s+", text.strip())[-1]
    if (text.count("?") != 1 or not question.endswith("?") or not _ESTIMATES.search(question)
            or not re.search(r"\b(?:which|difference|matter|time|estimate|duration)\b", question,
                             re.I)
            or _OTHER_DAY.search(text)
            or re.search(r"\b(?:fees?|costs?|price|traffic|why|where|how much|starts?|begins?|"
                         r"before that|earlier|later|subtract|won['’]t)\b", text, re.I)
            or re.search(r"\b(?:except|unless|at least|after|plus|extra|another|not|earliest)\b",
                         text, re.I)):
        return ""
    clocks, durations = list(_TIME.finditer(text)), list(_LENGTH.finditer(text))
    if (len(clocks), len(durations)) not in {(3, 0), (0, 3)}:
        return ""
    readings = clocks or durations
    if durations and len({m[2].lower().rstrip("s") for m in readings}) != 1:
        return ""
    pairs = [i for i in (0, 1)
             if re.fullmatch(r"\s+or\s+(?:at )?", text[readings[i].end():readings[i+1].start()],
                             re.I)]
    if len(pairs) != 1:
        return ""
    i = pairs[0]
    left, right = readings[i:i + 2]
    limit = readings[2 if i == 0 else 0]
    before = text[:limit.start()]
    if clocks:
        if not re.search(r"\b(?:by|deadline (?:is|of)) $", before, re.I):
            return ""
        if not re.search(r"\b(?:arriv\w*|finish\w*|deliver\w*|ready|done|here|end\w*)\b",
                         text[max(0, left.start() - 70):left.start()], re.I):
            return ""
    elif not (re.match(r" (?:left|available|remaining)\b", text[limit.end():], re.I)
              or re.search(r"\b(?:within|limit (?:is|of)) $", before, re.I)):
        return ""

    def value(match):
        return minutes(match.group()) if clocks else _count(match[1])

    if value(limit) in (value(left), value(right)):
        return ""  # Equality may require a strict cutoff.
    if value(left) > value(right):
        left, right = right, left
    if value(left) == value(right):
        return ""
    early, late = value(left) <= value(limit), value(right) <= value(limit)
    verdict = "Yes, it matters." if early != late else "It makes no difference."
    fit = ("Either fits." if late else "Neither fits." if not early else
           f"Only {left.group()} fits. {right.group()} is over the limit.")
    return (
        f"For the time limit alone: {verdict} The limit is {limit.group()}. {fit} "
        "Briefly compare both estimates against this limit. No lookup or follow-up needed."
    )
