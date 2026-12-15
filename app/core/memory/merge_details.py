"""Conservative vetoes for near-duplicate writes and generated consolidation text.

Similarity proposes a merge. A visible change in a quantity or a swap of
words within the same sentence frame is enough to keep the source rows apart.
Neither finding establishes that either source is false.
"""
from collections import Counter
import re

_SMALL = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(20), strict=True,
))
_TENS = dict(zip(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10),
    strict=True,
))
_TOKEN = re.compile(r"[+-]?\d+(?:[.,]\d+)*|[^\W\d_]+|[^\w\s]")
# In postpositive labels the identifying noun precedes the number. The
# next word in "room 12 upstairs" can change without changing the room.
_LABELS = frozenset("room platform route chapter page version topic episode seat".split())
_QUALIFIERS = {
    ("at", "least"), ("at", "most"), ("more", "than"), ("less", "than"),
    ("fewer", "than"), ("up", "to"), ("about",), ("around",), ("approximately",),
    ("over",), ("under",),
}


def _tokens(text):
    raw = _TOKEN.findall(text.casefold().replace("’", "'").replace("−", "-"))
    tokens = []
    i = 0
    while i < len(raw):
        word = raw[i]
        i += 1
        if word in _TENS:
            value = _TENS[word]
            j = i + 1 if raw[i:i + 1] == ["-"] else i
            if j < len(raw) and 1 <= _SMALL.get(raw[j], 0) <= 9:
                value += _SMALL[raw[j]]
                i = j + 1
            word = str(value)
        elif word in _SMALL:
            word = str(_SMALL[word])
        tokens.append(word)
    return tokens


def _quantities(tokens):
    quantities = []
    for i, token in enumerate(tokens):
        if not token.lstrip("+-")[:1].isdigit():
            continue
        # Bind the immediate unit when written. Two equal lists of numbers
        # can describe different inventories, dates or measurements.
        unit = tokens[i + 1] if i + 1 < len(tokens) else ""
        if not unit.isalpha() and unit not in {"%", "°"}:
            unit = ""
        if i and tokens[i - 1] in _LABELS:
            unit = tokens[i - 1]
        qualifier = tuple(tokens[max(0, i - 2):i])
        if qualifier not in _QUALIFIERS:
            qualifier = tuple(tokens[max(0, i - 1):i])
        currency = tokens[i - 1] if i and tokens[i - 1] in {"$", "£", "€", "¥"} else ""
        quantities.append((token, unit, currency, qualifier if qualifier in _QUALIFIERS else ()))
    return quantities


def _possessors(tokens):
    # Keep the explicit wording in e.g. "Robin's notebook". This is a veto
    # for different owners next to the same word, not a pronoun resolver.
    owners = {}
    for i in range(1, len(tokens) - 2):
        if tokens[i:i + 2] == ["'", "s"] and tokens[i + 2].isalpha():
            owners.setdefault(tokens[i + 2], set()).add(tokens[i - 1])
    return owners


def details_allow_merge(first: str, second: str) -> bool:
    if first == second:
        return True
    a, b = _tokens(first), _tokens(second)
    # A limit can reverse the advice in an otherwise nearly identical recollection.
    for marker in ("unless", "except"):
        if marker in a or marker in b:
            if marker not in a or marker not in b or a[a.index(marker):] != b[b.index(marker):]:
                return False
    if _quantities(a) != _quantities(b):
        return False
    if "'" in a and "'" in b:
        first_owners, second_owners = _possessors(a), _possessors(b)
        if any(first_owners[k] != second_owners[k] for k in first_owners.keys() & second_owners):
            return False
    # Detect an exchange within otherwise identical wording, including the
    # subject and the owner in a possessive. Ignore cosmetic punctuation.
    left = [word for word in a if word.isalnum()]
    right = [word for word in b if word.isalnum()]
    return left == right or len(left) != len(right) or Counter(left) != Counter(right)
