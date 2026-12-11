"""Bind a proposed naming credit to what its speaker actually said."""
import re

from app.core.infra import timephrase


_NAMING = re.compile(
    r"\b(?:named|renamed|nicknamed|dubbed|christened|coined|"
    r"gave .{1,60}? the (?:name|nickname)|"
    r"(?:calls?|called|calling) (?:it|this|that|them)|"
    r"(?:calls?|called|calling) (?:the|my|our|her|his|their) [\w-]+(?=\s+[\"“‘']))\s+", re.I,
)
_QUOTED = re.compile(r"""(?:"([^"\n]{1,65})"|“([^”\n]{1,65})”|‘([^’\n]{1,65})’|'(.{1,65})')""")
_TITLE = re.compile(r"(?:[A-Z][\w'-]*(?:\s+|$)){1,6}$")
_ADOPTION = re.compile(r"(?:let['’]s|I(?:['’]ll| will| want to))\s+"
                       r"(?:keep|use|go with)\s+(.+?)\s+as (?:its|the|our) (?:name|nickname)$",
                       re.I)
_UNNAMED = re.compile(r"\b(?:leav(?:e|es|ing)|left|keep(?:s|ing)?|kept)\b[^.!?]{1,65}"
                      r"\b(?:unnamed|nameless|untitled)\b|"
                      r"\b(?:doesn['’]t|does not) need a (?:name|title)\b", re.I)

_UNCERTAIN = re.compile(r"\b(?:not|never|if|maybe|perhaps|could|would|might|instead of|"
                        r"mistakenly|pretend|imagine|\w+n't)\b", re.I)


def mentions_unnamed_choice(text):
    return bool(_UNNAMED.search(text))


def leaves_unnamed(text):
    if not mentions_unnamed_choice(text) or "?" in text:
        return False
    # In this construction the negation affirms the choice to leave it unnamed.
    remainder = re.sub(r"\b(?:does not|doesn['’]t) need a (?:name|title)\b", "", text, flags=re.I)
    return not _UNCERTAIN.search(remainder.replace("’", "'"))


def _key(words):
    return " ".join(words.strip(" .!?\"'“”‘’").casefold().split())


def naming_label(text):
    """Recognize common explicit naming claims without treating every call as a name."""
    for match in _NAMING.finditer(text):
        tail = re.split(r"(?<=[.!?])\s+", text[match.end():], maxsplit=1)[0].strip().rstrip(".!")
        if re.match(r"(?:\S+\s+){0,4}after\b", tail, re.I):
            continue
        if quoted := _QUOTED.search(tail):
            return _key(next(group for group in quoted.groups() if group))
        direct = re.match(r"^(?:it|this|that|them)\s+(.+)$", tail, re.I)
        if direct:
            label = direct[1]
            if 1 <= len(label.split()) <= 5 and not re.search(r"[,;:!?]", label):
                return _key(label)
        elif title := _TITLE.search(tail):
            return _key(title[0])
    return ""


def supporting_words(label, rows, citations, *, unnamed=False):
    """Keep the original sentence so a namesake, reporter or adopter cannot become the author."""
    for row in reversed(rows):
        quotes = [c["quote"] for c in citations if c["message_id"] == row.id]
        if citations and not quotes:
            continue
        for line in re.split(r"(?<=[.!?])\s+|\n+", row.content.strip()):
            if (len(line) > 400 or not line.isprintable() or "[[" in line or "?" in line
                    or (not unnamed and _UNCERTAIN.search(line.replace("’", "'")))
                    or timephrase.has_relative_deictic(line)):
                continue
            if quotes and not any(q in line or line in q for q in quotes):
                continue
            words = line.rstrip(".!")
            acceptance = _ADOPTION.search(words)
            if unnamed:
                if leaves_unnamed(words):
                    return row, line
            elif naming_label(words) == label or acceptance and _key(acceptance[1]) == label:
                return row, line
    return None
