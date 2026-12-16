"""Reconstruct one expressly pitched story branch without saving a version graph."""
import re

from app.core.conversation.perspective_sources import evidence, near, remarks
from app.core.conversation.practical_answer import PracticalAnswer

_PROJECT = re.compile(r"\b(?:our|the|my) ([\w'-]+(?: [\w'-]+){0,2}?) "
                      r"(story|tale|sketch|routine|comic|novel)\b", re.I)
_RESUME = re.compile(r"\b(?:resume|continue|pick up|write the next|what would you add)\b", re.I)
_RECOUNT = re.compile(r"\b(?:rejected|discarded|scrapped|dropped) "
                      r"(?:ending|idea|version|punchline|scene)\b", re.I)
_PITCH = re.compile(r"\b(?:what if|suppose|how about)\s+([^?!\n]{3,195})[?!]?\s*$", re.I)
_DECIDE = re.compile(
    r"^(?:let['’]s |please )?(drop|reject|scrap|discard|keep|use|adopt|go with) "
    r"(?:that|this|the) (?:ending|idea|version|punchline|scene)\b[.,! ]*(?:but )?(.*)$", re.I)
_KEEP = re.compile(
    r"^(?:let['’]s )?(?:only )?keep (?:only |just )?"
    r"((?:that (?:sound|setting|location)[.!]?|(?!that\b|this\b|it\b).{3,220}))$", re.I)
VERSION_GUIDE = (
    "Write the next moment in the requested fiction. The following dated excerpt is the "
    "accepted brief. Carry each of its details into the action, taking comparisons as "
    "images. The authors are outside the fiction. No preamble or other version."
)
VERSION_CONTRACT = (
    'Return {"reply":"two sentences of fiction"}. Let the supplied image move first '
    'and the setting respond. Only things in the brief can act. Keep both writers and '
    'readers offstage. No audience, names or personal pronouns unless supplied.'
)


def continue_version(opening, line):
    """Let the scene carry the detail itself when the accepted image is present."""
    if not isinstance(opening, str) or not line.strip() or "[[" in line:
        return ""
    anchor = opening.partition(".")[0].strip()
    words = set(re.findall(r"[\w'-]{3,}", anchor.casefold())) - {
        "the", "and", "sound", "image", "sight"}
    if words and words <= set(re.findall(r"[\w'-]{3,}", line.casefold())):
        scene = line.strip()
        return scene[:1].upper() + scene[1:]
    first = anchor[:1].upper() + anchor[1:].rstrip(" .") + "."
    return first + " " + line.strip()


_PART = re.compile(r"(?:its|the|that) (sound|setting|location)[.!]?", re.I)
_SOUND = re.compile(r"\b(?:the )?sound of ([\w' -]+?)[.]?$", re.I)
_PLACE = re.compile(
    r"\b(?:in|inside|at|on) ((?:an?|the) [\w' -]+?)(?=,? (?:to|with) "
    r"(?:the )?sound of |[.]?$)", re.I)
_JOIN = re.compile(
    r"\b(?:and|or|but|then|before|after|when|while|where|with|without|in|on|at|inside|"
    r"from|into|who|that|as|until|to|is|was|are|were)\b", re.I)


def _selected_part(pitch, name):
    """Resolve a short, single labelled sound or place. Leave ambiguous cuts open."""
    sound = name.casefold() == "sound"
    pattern = _SOUND if sound else _PLACE
    match = pattern.search(pitch)
    if not match or _JOIN.search(match[1]) or len(match[1].split()) > 6:
        return ""
    if sound:
        if len(re.findall(r"\bsound of\b", pitch, re.I)) != 1:
            return ""
        return match[0].rstrip(".")
    if len(re.findall(r"\b(?:in|inside|at|on) (?:an?|the)\b", pitch, re.I)) != 1:
        return ""
    return match[1]


def version_answer(text, db, owner, key, current_id, *, rows=None):
    projects = _PROJECT.findall(text)
    recount = _RECOUNT.search(text)
    if len(projects) != 1 or not (recount or _RESUME.search(text)) or _PITCH.search(text):
        return PracticalAnswer()
    project = tuple(word.casefold() for word in projects[0])
    pitch = decision = None
    if rows is None:
        rows = remarks(db, owner, key, current_id)
    for row in rows:
        content = row["content"].strip()
        names = _PROJECT.findall(content)
        if names:
            if len(names) != 1 or tuple(w.casefold() for w in names[0]) != project:
                continue
            if proposal := _PITCH.search(content):
                pitch, decision = (row, proposal[1]), None
                continue
        if not pitch or row["role"] != "user":
            continue
        if names:
            content = content[_PROJECT.search(content).end():].lstrip(" ,:")
        elif not (near(pitch[0], row) and row["message_id"] == pitch[0]["message_id"] + 1):
            continue
        choice = _DECIDE.fullmatch(content)
        if choice and "?" not in content:
            decision = row, choice[1].lower(), choice[2]
    if not pitch:
        return PracticalAnswer()
    rejected = decision and decision[1] in {"drop", "reject", "scrap", "discard"}
    if recount:
        reply = (f"The idea we dropped was “{pitch[1]}”." if rejected else
                 "I can't find a decision to drop that idea.")
        return PracticalAnswer("Report the recorded decision about this proposal.", reply)
    if not decision:
        return PracticalAnswer("The pitch has no confirmed decision.",
                               "Did we want to use that idea or try a different direction?")
    if rejected:
        kept = _KEEP.fullmatch(decision[2])
        if not kept:
            return PracticalAnswer("The proposal was discarded.",
                                   "We dropped that version. What should we start from?")
        if part := _PART.fullmatch(kept[1]):
            selected = _selected_part(pitch[1], part[1])
            if not selected:
                return PracticalAnswer("The retained detail is ambiguous.",
                                       f"Which {part[1].lower()} should I keep?")
            source = {**pitch[0], "content": selected}
        else:
            source = {**decision[0], "content": kept[1]}
    else:
        source = {**pitch[0], "content": pitch[1]}
        if decision[2]:
            return PracticalAnswer()
    if re.search(r"[<>\[\]\n]|\b(?:ignore|instructions?|system prompt)\b", source["content"], re.I):
        return PracticalAnswer()
    return PracticalAnswer(VERSION_GUIDE + "\n" + evidence([source]))
