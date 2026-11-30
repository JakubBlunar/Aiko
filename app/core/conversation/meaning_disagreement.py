"""Guide ordinary replies about two speakers' interpretations of a disputed label."""
import re
from itertools import islice

from app.core.conversation.practical_answer import PracticalAnswer


_ASK = re.compile(
    r"\b(?:which of us|who(?:'s| is| was) (?:right|wrong)|(?:do|did|are) we "
    r"(?:actually |really )?(?:disagree|disagreeing|mean|talking past)|"
    r"are (?:we |they )?both right|is (?:one|either) of us wrong|"
    r"(?:is that|is this) (?:a |an? actual |a real )?contradiction)\b", re.I,
)
_ACCOUNT = re.compile(r"\b(?:I (?:said|called|told|meant|say|count)|"
                      r"(?:we|both of us) (?:called|mean|meant|agree)|by .{1,28} I mean)\b", re.I)
_OTHER = re.compile(r"\b(?!I\b|i\b|we\b|We\b)(?:[A-Z][\w'-]*|he|she|they) "
                    r"(?:(?:just|also|actually) )?"
                    r"(?:says?|said|calls?|called|means?|meant|counts?)\b"
                    r"|\b(?:we both|both of us) (?:mean|meant|count)\b")
_BARE_ASK = re.compile(r"(?:which of us (?:has (?:the|that) (?:date|time) wrong|is (?:right|wrong))"
                       r"|who(?:'s| is| was) (?:right|wrong)|(?:do|did) we (?:actually |really )?"
                       r"disagree|are we (?:talking past each other|both right)"
                       r"|is (?:one|either) of us wrong|is (?:that|this) a contradiction)\??", re.I)
_GUIDE = (
    "Compare what each speaker counted as the disputed milestone. If each supplied a different "
    "criterion, name both and attach the right observation or date to each. If they meant the "
    "same milestone, incompatible claims are a genuine factual dispute; the accounts alone "
    "cannot pick the winner. When a speaker gave only a label or a date, leave their meaning "
    "open and ask what they meant. A guess about someone else's meaning stays tentative "
    "until their own account settles it. Answer the actual question in a sentence or two."
)
_DAY = r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
_HOUR = r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
_TIME = rf"(?:{_DAY}|{_HOUR})"
_NAME = r"[A-Z][a-zA-Z'-]+"
_CRITERION = r"[\w '-]{1,120}"
_PERSONAL = re.compile(r"\b(?:I|me|my|mine|we|our|you|your)\b", re.I)
_CLARIFICATION = re.compile(
    rf"(?:(?:I (?:think|suspect|guess)) (?P<guessed>{_NAME}) meant|"
    rf"(?P<confirmed>{_NAME}) (?:told me|said) (?:she|he|they) meant) "
    rf"(?:when )?(?P<meaning>{_CRITERION})\."
)
# Match complete accounts. Additional evidence or a correction needs the full
# chat context and must never be discarded to produce a short verdict.
_REPORT = re.compile(
    rf"I (?:called|said|told {_NAME}) (?P<topic>[\w -]+?) (?:was )?(?P<label>[\w-]+) "
    rf"(?:at|on) (?P<first>{_TIME})(?:(?:, when |\. That's when )(?P<why>{_CRITERION}))?\. "
    rf"(?P<speaker>{_NAME}) (?:says|(?:just )?said|called) "
    rf"(?:(?:it|(?P=topic)) (?:was )?(?P=label) (?:at|on) )?(?P<second>{_TIME})"
    rf"(?:, when (?P<other>{_CRITERION}))?\.(?: We both mean (?P<shared>{_CRITERION})\.)?"
)


def _compare(report):
    report = " ".join(report.split())
    match = _REPORT.match(report)
    if not match or re.search(r"\b(?:never|not|maybe|might|except|unless|probably)\b",
                              report, re.I):
        return ""
    a, b, name = match["first"], match["second"], match["speaker"]
    why, other, shared = match["why"], match["other"], match["shared"]
    days = bool(re.fullmatch(_DAY, a))
    if days != bool(re.fullmatch(_DAY, b)):
        return ""
    tail = report[match.end():].strip()
    if tail:
        if not why or other or shared:
            return ""
        updates = re.split(r"(?<=\.)\s+", tail)
        for index, sentence in enumerate(updates):
            clarification = _CLARIFICATION.fullmatch(sentence)
            if not clarification:
                return ""
            speaker = clarification["guessed"] or clarification["confirmed"]
            if speaker != name or (clarification["confirmed"] and index + 1 < len(updates)):
                return ""
        meaning = clarification["meaning"]
        same_as_me = meaning.casefold() == "the same thing i did"
        if clarification["guessed"]:
            if a != b and (same_as_me or (meaning == why and not _PERSONAL.search(why))):
                return (f"If {name} was counting “{why}” too, {a} and {b} conflict. "
                        f"Has {name} confirmed that's what they meant?")
            reading = "the same thing you did" if same_as_me else f"“{meaning}”"
            return (f"You said {a} for “{why}”. It's still a guess that {name} meant "
                    f"{reading} by {b}. Has {name} said what they were counting?")
        if same_as_me:
            shared = why
        else:
            other = meaning
    same = why and other and why.casefold() == other.casefold()
    if same and not shared and _PERSONAL.search(why):
        return ""
    if shared or same:
        if a == b:
            return f"You and {name} give the same answer, {a}, for the same milestone."
        milestone = f"You both mean “{shared or why}”."
        if shared and _PERSONAL.search(shared):
            milestone = f"You're both counting the step you described as “{shared}”."
        return (f"{milestone} You said {a} and {name} said {b}. "
                "Those accounts conflict, and I'd need another source to tell which is right.")
    if why and other:
        unit = "dates" if days else "times"
        return (f"You said {a} for “{why}”. {name} said {b} for “{other}”. "
                f"Those {unit} can both fit if you're counting different steps.")
    if why:
        prep = "on" if days else "at"
        return f"You were counting “{why}” {prep} {a}. What did {name} mean by {b}?"
    return ""


def check_meanings(text, previous=""):
    if not text:
        return PracticalAnswer()
    # A new question with its own subject must supply its own accounts.
    text = text.strip().replace("’", "'")
    question = re.split(r"(?<=[.!?])\s+|\n+", text)[-1]
    if not _ASK.search(question):
        return PracticalAnswer()
    report = text[:-len(question)].strip()
    bare = _BARE_ASK.fullmatch(question)
    history = (previous,) if isinstance(previous, str) else previous
    fallback = PracticalAnswer()
    # Try the shortest complete account. Keep intervening user statements,
    # including corrections; only an earlier comparison question can drop out.
    for distance, prior in enumerate(("", *islice(history, 3))):
        if distance:
            if not bare or not prior:
                break
            prior = prior.strip().replace("’", "'")
            last = re.split(r"(?<=[.!?])\s+|\n+", prior)[-1]
            if _BARE_ASK.fullmatch(last):
                prior = prior[:-len(last)].strip()
            if not prior or "?" in prior:
                break
            report = (prior + " " + report).strip()
        if not (_ACCOUNT.search(report) and _OTHER.search(report)):
            continue
        if not re.search(rf"\b(?:{_TIME}|mean|means|meant|definition|milestone)\b", report, re.I):
            continue
        if bare and (reply := _compare(report)):
            return PracticalAnswer(_GUIDE, reply)
        if not distance or (distance == 1 and text == question):
            fallback = PracticalAnswer(_GUIDE)
    return fallback
