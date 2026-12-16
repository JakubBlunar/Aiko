"""Resolve explicit project titles inside the bounded retrospective history."""
from collections import defaultdict
import re


_RENAME = re.compile(
    r"(?:I|we) renamed (?:our|the) ([\w '’-]{2,65}?) to (?:the )?([\w '’-]{2,65})[.!]?", re.I,
)
_UNCLEAR = re.compile(r"\b(?:and|or|but|if|unless|maybe|because|instead|after|before|"
                      r"until|when|while|again|temporarily|for|from|on|in)\b", re.I)


def renames(rows, projects):
    """Only direct, unambiguous declarations after the original aim count."""
    declarations = defaultdict(list)
    targets = defaultdict(set)
    for row in rows:
        if row["role"] != "user":
            continue
        match = _RENAME.fullmatch(row["content"].strip())
        if not match:
            continue
        old, new = (" ".join(part.casefold().split()) for part in match.groups())
        if old == new or _UNCLEAR.search(new):
            continue
        declarations[old].append((new, row))
        targets[new].add(old)
    aliases = {}
    conflicts = set()
    for old, changes in declarations.items():
        if old not in projects:
            continue
        for new, row in changes:
            if row["message_id"] <= projects[old][0]["message_id"]:
                continue
            if (new in projects or new in declarations or len(targets[new]) > 1
                    or len(changes) != 1):
                conflicts.update((old, new))
                continue
            aliases[new] = (old, row)
    return aliases, conflicts


def title_pattern(name, names):
    """Avoid another owner's copy, shared head nouns and longer object names."""
    titles = [name]
    words = name.split()
    if len(words) >= 3:
        short = " ".join(words[1:])
        if not any(n != name and (n == short or n.endswith(" " + short)) for n in names):
            titles.append(short)
    return re.compile(
        r"\b(?:the|our) (?:" + "|".join(re.escape(t) for t in titles)
        + r")(?=[.,!?;:]|$| (?:to|for|from|with|on|at|in|by|during|last|yesterday|"
          r"already|after|before|and|but|is|was|are|were|has|had|can|still|again|"
          r"after all|yet|when|while|so|because|did|does|if|instead|twice)\b)", re.I,
    )
