"""Small, turn-local comparisons of a decision window and the information available."""
import re

WINDOW = (
    "Consider what the timing actually permits. Compare when the missing information "
    "arrives with the last point when a decision can still be reversed. If payment is "
    "involved, separate the risk of losing money after committing from the risk of losing "
    "availability while waiting. A deadline for undoing a choice does not tell you when "
    "the opportunity itself expires. Keep the decision open and stick to the stated terms. "
    "Answer the comparison in two brief sentences."
)
CONTRACT = (
    "Return {\"quote\":\"copy the refund deadline from the "
    "message\",\"reply\":\"explain just this comparison in two "
    "sentences\"}."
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


def window_facts(text):
    """Supply facts only if an explicit question links a release cutoff and new information."""
    if ("?" not in text or "refund" not in text.lower() or _OTHER_DAY.search(text)
            or not re.search(r"\b(?:wait\w*|compar\w*|options?|worth|should|better)\b", text, re.I)
            or not re.search(r"\b(?:sell out|last|limited|taken|someone else)\b", text, re.I)
            or re.search(r"\b(?:non|not|partial\w*|fee|penalty|except|unless|no refund|already|"
                         r"won['’]t know|isn['’]t refundable|can['’]t cancel)\b", text, re.I)):
        return ""
    cutoffs, news, now = [], [], []
    for mark in _TIME.finditer(text):
        prefix = text[max(0, mark.start() - 70):mark.start()]
        if _REFUND.search(prefix):
            cutoffs.append(mark.group())
        elif _NEWS.search(prefix):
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
        f"Learning the answer at {update} comes before the refund cutoff at {cutoff}, "
        "so if you reserve now there's still time to cancel and recover your payment."
        if gap > 0 else
        f"Learning the answer at {update} comes after the refund cutoff at {cutoff}, "
        "so holding until you know puts your payment at risk if it doesn't work out."
    )
    return (
        "In your own words give just this comparison, no extra advice. "
        + timeline + " If you wait to reserve you risk availability but no money."
    )
