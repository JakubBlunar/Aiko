"""Guide ordinary replies about two speakers' interpretations of a disputed label."""
import re
from itertools import islice

from app.core.conversation.practical_answer import PracticalAnswer


_CONFLICT = r"(?:are we contradicting each other|do (?:those|these|our|the) accounts conflict)"
_BOTH = r"(?:can|could|do) both (?:dates|times|accounts) (?:make sense|fit|be right)"
_ASK = re.compile(
    rf"\b{_CONFLICT}\b|"
    rf"\b{_BOTH}\b|"
    r"\b(?:which of us|who(?:'s| is| was) (?:right|wrong)|(?:do|did|are) we "
    r"(?:actually |really )?(?:disagree|disagreeing|mean|talking past)|"
    r"are (?:we |they )?both right|is (?:one|either) of us wrong|"
    r"(?:is that|is this) (?:a |an? actual |a real )?contradiction)\b", re.I,
)
_ACCOUNT = re.compile(r"\b(?:for me|I (?:said|called|told|meant|say|count)|"
                      r"(?:we|both of us) (?:called|mean|meant|agree)|by .{1,28} I mean)\b", re.I)
_OTHER = re.compile(r"\b(?!I\b|i\b|we\b|We\b)(?:[A-Z][\w'-]*|he|she|they) "
                    r"(?:(?:just|also|actually) )?"
                    r"(?:says?|said|calls?|called|means?|meant|counts?)\b"
                    r"|\b(?:we both|both of us) (?:mean|meant|count)\b")
_BARE_ASK = re.compile(rf"(?:{_CONFLICT}|which of us (?:has (?:the|that)"
                       r" (?:date|time) wrong|is (?:right|wrong))"
                       r"|who(?:'s| is| was) (?:right|wrong)|(?:do|did) we (?:actually |really )?"
                       r"disagree|are we (?:actually |really )?(?:disagreeing|talking past "
                       r"each other|both right)"
                       r"|is (?:one|either) of us wrong|is (?:that|this) a contradiction)\??", re.I)
_GUIDE = (
    "Compare what each speaker counted as the disputed milestone. If each supplied a different "
    "criterion, name both and attach the right observation or date to each. If they meant the "
    "same milestone, incompatible claims are a genuine factual dispute; the accounts alone "
    "cannot pick the winner. When a speaker gave only a label or a date, leave their meaning "
    "open and ask what they meant. A guess about someone else's meaning stays tentative "
    "until their own account settles it. A later explanation can clarify an earlier date. "
    "Use only the two events stated. Never invent another stage to reconcile dates. "
    "Answer in one or two short sentences."
)
DATE_COMPARISON = _GUIDE + " Compare the two dates in this message."
_DAY = r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
_HOUR = r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
_TIME = rf"(?:{_DAY}|{_HOUR})"
_NAME = r"[A-Z][a-zA-Z'-]+"
_CRITERION = r"[\w '-]{1,120}"
_PERSONAL = re.compile(r"\b(?:I|me|my|mine|we|our|you|your)\b", re.I)
_CLARIFICATION = re.compile(
    rf"(?:(?:By [“\"]?(?P<label>[\w-]+)[”\"]?,? )?(?P<direct>I|{_NAME}) meant|"
    rf"I (?:think|thought|suspect|guess|figured|assumed) (?P<guessed>{_NAME}) meant|"
    rf"(?P<confirmed>{_NAME}) (?:told me|said|clarified|explained) (?:that )?"
    rf"(?:she|he|they) meant) (?P<when>when )?(?P<meaning>{_CRITERION})\."
)
_SAME = {"the same thing i did", "the same thing as me", "the same as me", "what i meant"}
# Match complete accounts. Additional evidence or a correction needs the full
# chat context and must never be discarded to produce a short verdict.
_REPORT = re.compile(
    rf"I (?:called|said|told {_NAME}) (?P<topic>[\w -]+?) (?:was )?(?P<label>[\w-]+) "
    rf"(?:(?:at|on) (?P<first>{_TIME})(?:(?:,? when |\. That's when )(?P<why>{_CRITERION}))?"
    rf"|when (?P<before>{_CRITERION}) (?:on|at) (?P<first_end>{_TIME}))\. "
    rf"(?P<speaker>{_NAME}) (?:says|(?:just )?said|called) "
    rf"(?:(?:it|(?P=topic)) (?:was )?(?P=label) "
    rf"(?:(?:at|on) (?P<second>{_TIME})|when (?P<before_other>{_CRITERION}) "
    rf"(?:on|at) (?P<second_end>{_TIME}))|(?P<bare>{_TIME}))"
    rf"(?:,? when (?P<other>{_CRITERION}))?\.(?: We both mean (?P<shared>{_CRITERION})\.)?"
)


def _definitions(match, tail):
    """Keep each explanation with its speaker, regardless of telling order."""
    if match["before_other"] and match["other"]:
        return None
    why = match["why"] or match["before"]
    other = match["other"] or match["before_other"]
    shared = match["shared"]
    guess = None
    if not tail:
        return why, other, shared, guess
    if shared:
        return None
    for sentence in re.split(r"(?<=\.)\s+", tail):
        detail = _CLARIFICATION.fullmatch(sentence)
        if not detail or (detail["label"] and detail["label"].lower() != match["label"].lower()):
            return None
        speaker = detail["direct"] or detail["guessed"] or detail["confirmed"]
        meaning = detail["meaning"]
        if not (detail["when"] or detail["label"] or meaning.casefold() in _SAME):
            # "I meant to ask" or "Jo meant another episode" changes the reading.
            if detail["direct"] or meaning.startswith(("to ", "another ", "a different ")):
                return None
        if detail["direct"] == "I":
            if why:
                return None
            why = meaning
        elif speaker != match["speaker"] or other:
            return None
        elif detail["guessed"]:
            guess = meaning
        else:
            other, guess = meaning, None
    return why, other, shared, guess


def _same_event(first, second):
    # A final additive "too" can mark agreement. Keep all other qualifiers.
    return first.casefold().removesuffix(" too") == second.casefold().removesuffix(" too")


def _repeated_action(first, second):
    # A reported "I" can be ambiguous. Only link an explicit same-object
    # reference with the same actor and action, never a shared noun alone.
    echo = re.fullmatch(r"(I [a-z]+) (?:that|the) (?:very )?same ([\w-]+)", second)
    return bool(echo and first in (echo[1] + " it", echo[1] + " the " + echo[2]))


def _compare(report):
    report = " ".join(report.split())
    match = _REPORT.match(report)
    if not match or re.search(r"\b(?:never|not|maybe|might|except|unless|probably)\b|n't\b",
                              report, re.I):
        return ""
    a = match["first"] or match["first_end"]
    b = match["second"] or match["second_end"] or match["bare"]
    name = match["speaker"]
    if any(re.search(rf"\b(?:on|at) {_TIME}\b", detail or "")
           for detail in (match["before"], match["before_other"])):
        return ""
    days = bool(re.fullmatch(_DAY, a))
    if days != bool(re.fullmatch(_DAY, b)):
        return ""
    definitions = _definitions(match, report[match.end():].strip())
    if not definitions:
        return ""
    why, other, shared, guess = definitions
    if guess:
        if not why:
            return ""
        same_as_me = guess.casefold() in _SAME
        if a != b and (same_as_me or (_same_event(why, guess) and not _PERSONAL.search(why))):
            return (f"If {name} was counting “{why}” too, {a} and {b} conflict. "
                    f"Has {name} confirmed that's what they meant?")
        reading = "the same thing you did" if same_as_me else f"“{guess}”"
        return (f"You said {a} for “{why}”. It's still a guess that {name} meant "
                f"{reading} by {b}. Has {name} said what they were counting?")
    if why and other and other.casefold() in _SAME:
        shared = why
    if why and other and not shared and _repeated_action(why, other):
        if a == b:
            return f"You and {name} give the same answer, {a}, for that step."
        return (f"You said {a} for “{why}”. {name} said {b} for “{other}”. If that's the same "
                "action, those accounts conflict. I'd need another source to tell which is right.")
    same = why and other and _same_event(why, other)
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
        return f"For you, {a} meant “{why}”. What did {name} mean by {b}?"
    if other and other.casefold() not in _SAME:
        return f"For {name}, {b} meant “{other}”. What did you mean by {a}?"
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
    if (_ACCOUNT.search(report) and _OTHER.search(report)
            and len(re.findall(rf"\b{_TIME}\b", report)) >= 2
            and re.fullmatch(_BOTH + r"\?", question, re.I)):
        return PracticalAnswer(DATE_COMPARISON)
    bare = _BARE_ASK.fullmatch(question)
    history = (previous,) if isinstance(previous, str) else previous
    fallback = PracticalAnswer()
    # Try the shortest complete account. Keep intervening user statements,
    # including corrections; only an earlier comparison question can drop out.
    for distance, prior in enumerate(("", *islice(history, 5))):
        if distance:
            if not bare or not prior:
                break
            prior = prior.strip().replace("’", "'")
            last = re.split(r"(?<=[.!?])\s+|\n+", prior)[-1]
            if _BARE_ASK.fullmatch(last):
                prior = prior[:-len(last)].strip()
                if not prior:
                    continue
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
