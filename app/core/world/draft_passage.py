"""Compare one boundary of a named work across its verified saved revisions."""
import re

from app.core.conversation.practical_answer import PracticalAnswer


_REQUEST = re.compile(
    r"(?:(?P<own>did you|have you(?: ever)?) (?:try a different|tried a different|"
    r"change the|changed the|rewrite the|rewritten the)|(?P<how>how did the)|"
    r"what changed (?:in|about) the) "
    r"(?P<part>opening|ending|(?:first|last) (?:line|sentence)) (?:of|for|in|to) "
    r"(?P<title>[^?\n!]{2,102}?)(?(how) change)[?.!]*"
    r"(?:\s+what (?:changed|was different)[?.!]*)?", re.I)
_BOUNDARY = re.compile(
    r"(?:does (?P<work>[^?\n!]{2,102}?) still (?P<verb>start|begin|end|finish) "
    r"(?:the same way|like it used to)|"
    r"(?P<own>did you(?: ever)? change|have you(?: ever)? changed) how "
    r"(?P<draft>[^?\n!]{2,102}?) (?P<action>starts|begins|ends|finishes))[?.!]*", re.I,
)


def _compare(rows, part):
    if len(rows) < 2:
        return f"I only have one saved version, so I can't compare the {part}."
    index = 0 if part == "opening" or part.startswith("first ") else -1
    edge = "first" if index == 0 else "last"
    lines = [[line.strip() for line in row["text"].splitlines() if line.strip()] for row in rows]
    if not all(lines):
        return "I can't verify that passage."
    unit = "line"
    prose = all(row.get("form") != "poem" for row in rows)
    if "sentence" in part or (prose and "line" not in part and any(len(g) == 1 for g in lines)):
        # A one-paragraph story can have a new ending and the same first sentence.
        lines = [re.split(r"(?<=[.!?])\s+", row["text"].strip()) for row in rows]
        unit = "sentence"
    passages = [group[index] for group in lines]
    original, latest = passages[0], passages[-1]
    label = f"{edge} {unit}"
    if all(text == original for text in passages):
        return f"The {label} stayed the same in every saved version."
    if latest == original:
        return f"I tried a different {label}, then went back to the original one."
    if any(len(s) > 160 or not s.isprintable() or re.search(r"\[\[|[<>]", s)
           for s in (original, latest)):
        return f"I changed the {label} between the first and latest drafts."
    return f"My original {label} was “{original}” The latest is “{latest}”"


def passage_answer(text, histories):
    if not text or len(text) > 210:
        return PracticalAnswer()
    request = re.sub(r"^remind me[, :]+", "", text.strip(), flags=re.I)
    if match := _REQUEST.fullmatch(request):
        title, part = match["title"], match["part"].lower()
    elif match := _BOUNDARY.fullmatch(request):
        title = match["work"] or match["draft"]
        verb = (match["verb"] or match["action"]).lower()
        part = "opening" if verb.startswith(("start", "begin")) else "ending"
    else:
        return PracticalAnswer()
    title = title.strip(" \"“”*").casefold()
    if not title or re.search(r"\b(?:and|then) (?:please|can|could|will|write|show)\b", title):
        return PracticalAnswer()
    works = [rows for rows in histories()
             if any(row["title"].strip().casefold() == title for row in rows)]
    if len(works) > 1:
        reply = "I have more than one draft by that name. Which one do you mean?"
    elif not works:
        if not match["own"]:
            return PracticalAnswer()
        reply = "I can't find a draft of my own under that title."
    else:
        reply = _compare(works[0], part)
    return PracticalAnswer("Compare only the requested part of my saved drafts.", reply)
