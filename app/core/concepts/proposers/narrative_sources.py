"""Separate unconnected named stories in a viewing or reading cluster."""
from dataclasses import replace
import re


_MEDIA = re.compile(r"\b(?:anime|manga|episodes?|series|novels?|movies?|films?|"
                   r"(?:the|a|both|two) shows?|viewing)\b", re.I)
_WATCHED_IN = re.compile(r"\bwatched\b[^.!?]*\bin [A-Z][\w'-]+ [A-Z][\w'-]+")
_NAME = re.compile(r"\b[A-Z][\w'-]*(?:[ \t]+[A-Z][\w'-]*)*")
_FUNCTION_WORDS = set("A An And At But During For From He Her His I In It On Our She That The "
                      "Their Then They This We When While With After Before".lower().split())
_COMPARISON = re.compile(r"\b(?:compar(?:e[ds]?|ing|ison)|prefer(?:red|s)?)\b", re.I)
_OTHER_WORK = re.compile(r"\b(?:(?:the|those) two|the other (?:one|show|series|book|film))\b",
                         re.I)


def _names(text, ignored):
    names = set()
    for match in _NAME.finditer(text):
        phrase = []
        for word in (*match.group().split(), ""):
            if not word or word.casefold() in ignored:
                if phrase:
                    names.add(" ".join(phrase).casefold())
                    phrase = []
            else:
                phrase.append(word.removesuffix("'s"))
    return names


def narrative_sources(candidate, ctx, max_steps):
    """Keep unknown beats unassigned when the receipts name disconnected casts or works."""
    notes = candidate.memories
    if len(notes) > max_steps:
        head = max_steps // 2
        notes = notes[:head] + notes[-(max_steps - head):]
    if not (_MEDIA.search(candidate.label) or any(
        _MEDIA.search(m.content) or _WATCHED_IN.search(m.content) for m in notes
    )):
        return [candidate]
    ignored = _FUNCTION_WORDS | set((ctx.user_name + " " + ctx.assistant_name).lower().split())
    groups = []
    unknown = []
    for index, memory in enumerate(notes):
        names = _names(memory.content, ignored)
        if not names:
            unknown.append(index)
            continue
        indices = [index]
        for group in groups.copy():
            if group[0] & names:
                names.update(group[0])
                indices.extend(group[1])
                groups.remove(group)
        groups.append((names, indices))
    if len(groups) < 2:
        return [candidate]
    # A comparison may refer back to both stories without repeating either title.
    if any(_COMPARISON.search(note.content) and (i in unknown or _OTHER_WORK.search(note.content))
           for i, note in enumerate(notes)):
        return [candidate]
    if unknown:
        groups.append((set(), unknown))
    return [replace(candidate, label=", ".join(sorted(names))[:120] or "unnamed story",
                    memories=[notes[i] for i in sorted(indices)]) for names, indices in groups]
