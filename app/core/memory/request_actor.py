"""Narrow backstop for turning the speaker's own action into a requested action."""
import re

_SELF = re.compile(r"\bi(?:'ll| will| am)?\s+([a-z]{3,})\b", re.I)
_REQUEST = re.compile(
    r"\b(?:asks?|asked|requests?|requested|wants?|wanted) (?:[A-Z]\w*|you|her|him|them) to\b"
)
_SKIP = frozenset(
    "was have had want need wish like love ask asked prefer think know can may".split()
)


def assigns_speaker_action(claim, turns, *, guide=False):
    """Only veto a positive attribution with an exclusive first-person action."""
    if not guide and not _REQUEST.search(claim):
        return False
    source = " ".join(turns).lower().replace("’", "'")
    for match in _SELF.finditer(source):
        verb = match[1]
        if verb in _SKIP or len(re.findall(rf"\b{verb}\b", source)) != 1:
            continue
        start = 0 if guide else _REQUEST.search(claim).end()
        if not re.search(rf"(?:^|\band |\bplease ){verb}\b", claim[start:].strip(), re.I):
            continue
        # A question or a quoted instruction may change the point of view.
        if '"' in source or "?" in source or "“" in source:
            continue
        return True
    return False
