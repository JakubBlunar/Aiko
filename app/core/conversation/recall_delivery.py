"""Say short verified accounts from the listener's perspective.

Call only after matching the question and checking the original messages.
Keep the whole report in quotes if even one clause is ambiguous.
"""
import re

from app.core.infra import timephrase
from app.core.memory.day_account import day_details


def personal_line(words):
    """Change only the speaker of a simple first-person report, never a group's 'we'."""
    if timephrase.has_relative_deictic(words):
        return ""
    sentences = []
    for line in re.split(r"(?<=[.!]) ", words):
        match = re.fullmatch(r"(My|I(?:['’](?:d|m|ve|ll))?) ([\w -]+[.!]?)", line)
        if not match or re.search(
                r"\b(?:I|we|us|our|ours|me|mine|myself|ourselves|you|your|yours|yourself|"
                r"said|says?|asked|told|called|wrote|read|quoted|named|pretend|imagine|"
                r"if|unless|wish)\b", match[2], re.I):
            return ""
        subject = {"My": "Your", "I": "You", "I'm": "You're", "I've": "You've",
                   "I'd": "You'd", "I'll": "You'll"}[match[1].replace("’", "'")]
        body = re.sub(r"\bmy\b", "your", match[2])
        if subject == "You":
            if re.search(r"\b(?:am|was)\b", body) and not body.startswith(("was ", "am ")):
                return ""
            body = re.sub(r"^was ", "were ", body)
            body = re.sub(r"^am ", "are ", body)
        sentences.append(subject + " " + body.rstrip(".!") + ".")
    return " ".join(sentences)


def activity_report(earlier, update):
    """Keep the former activity, a later step and a wish separate from a conclusion."""
    past, latest = personal_line(earlier), personal_line(update)
    if not past.startswith("You used to ") or not latest:
        return ""
    # Only join an explicitly independent wish. A purpose or a plan
    # would say more about the step than the speaker told us.
    latest = re.sub(r"\. You(?= would (?:love|like) |'d love | hope | want )", ", and you", latest)
    return f"I remember you {past[4:]} {latest}"


def repeated_report(first, second):
    """Share the identical predicate only after the caller has verified the two instances."""
    one, two = personal_line(first), personal_line(second)
    predicate, sep, detail = two.partition(" after ")
    if (one and sep and " another " in detail
            and predicate + sep + detail.replace(" another ", " a ") == one
            and not re.search(r"\b(?:not|never|no|rarely|hardly|barely|only|maybe|might|"
                              r"think|unsure|could|and|or|but)\b", two, re.I)):
        return f"{one[:-1]}, and again after {detail}"
    return ""


def occasion(lines):
    """Lead with the corrected day only when the correction names the original day."""
    details = [day_details(line) for line in lines]
    if not all(details):
        return ""
    stories = [personal_line(story) for _, _, story in details]
    if not all(stories):
        return ""
    dates = [day.rstrip(".!") for _, day, _ in details]
    first, last = dates[0], dates[-1]
    if " " in first and len(lines) > 1:
        return ""
    if " " not in last:
        if len(lines) > 1 and first.casefold() != last.casefold():
            return ""
        when = f"It was {last}."
    elif last.startswith("It was ") and ". " not in last and (
            len(lines) == 1 or last.casefold().endswith(", not " + first.casefold())):
        when = last + "."
    elif last.startswith(("Maybe ", "I think it was ")):
        # Keep uncertainty with the date, not the separately reported event.
        if ". " in last and not re.search(r"\. I['’]m not sure (?:which|what) day$", last):
            return ""
        possible = last.partition(". ")[0].removeprefix("Maybe ").removeprefix("I think it was ")
        prior = f"You first mentioned {first}, then " if len(lines) > 1 else "You "
        when = prior + f"thought it might have been {possible}."
        if ". " in last:
            when = when[:-1] + ", but you weren't sure."
    else:
        return ""
    return when + " " + " ".join(dict.fromkeys(stories))
