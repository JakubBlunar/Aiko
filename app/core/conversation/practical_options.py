"""Let the ordinary choice pass weigh two descriptions without embellishing either."""
from dataclasses import dataclass
import re

from app.core.memory.activity_reports import place_label, practical_feature

_PAIR = re.compile(r", (the [\w-]+(?: [\w-]+){0,4}) or (the [\w-]+(?: [\w-]+){0,4})\?$", re.I)
_SUGGEST = re.compile(
    r"(?:(?:I['’]d|I would) (?:pick|choose|try|go with|go for|suggest|recommend|lean toward)"
    r"|(?:let['’]s|maybe) (?:try|go with)|how about|maybe|try|go with|my pick is) ", re.I)


@dataclass(frozen=True)
class Options:
    names: tuple[str, str]
    features: tuple[str, str]

    def material(self, request):
        left, right = self.features
        return (f"1. {left or 'Unknown'}\n2. {right or 'Unknown'}\n{request}\n"
                'Return {"aim":"their explicit wish","fit":"what helps vs what opposes it",'
                '"pick":1 or 2 or null,"suggest":"briefly suggest only that name"}. '
                'Follow their wish even if unusual. No supporting detail? Pick null.')

    def reply(self, result):
        pick = result.get("pick") if isinstance(result, dict) else None
        if type(pick) is int and pick in (1, 2) and self.features[pick - 1]:
            name, feature = self.names[pick - 1], self.features[pick - 1]
            suggestion = result.get("suggest")
            opening = f"I’d try {name}."
            if isinstance(suggestion, str) and len(suggestion) < 85:
                plain = suggestion.strip().rstrip(".!?")
                if (_SUGGEST.sub("", plain, count=1).casefold() == name.casefold()
                        and "\n" not in plain):
                    opening = plain[0].upper() + plain[1:] + ("?" if "?" in suggestion else ".")
            if feature.casefold().startswith(name.casefold() + " "):
                feature = "It" + feature[len(name):]
            else:
                feature = re.sub(r"^The ([\w -]+?) (?:of|to) " + re.escape(name) + " ",
                                 r"Its \1 ", feature, flags=re.I)
            return f"{opening} {feature.rstrip('.!')}."
        if any(self.features):
            return "I’m not sure which would suit you better from what I remember."
        return "I’m not sure which would suit you better. What are the two like?"


def described_options(request, previous, accounts, context):
    """Only for a simple named pair. Richer context stays in the normal choice pass."""
    match = _PAIR.search(request)
    if not match or not all(place_label(n) for n in match.groups()):
        return None
    names = match.groups()
    if any(n.casefold() in other.casefold() for n, other in (names, names[::-1])):
        return None
    statements = [s for text in previous for s in re.split(r"(?<=[.!])\s+", text)]
    if isinstance(accounts, tuple):
        statements.extend(entry[2] for entry in accounts if isinstance(entry, tuple)
                          and len(entry) == 3 and isinstance(entry[2], str))
    features = []
    for name in names:
        key = re.compile(r"\b" + re.escape(name) + r"\b", re.I)
        relevant = {s for s in statements if key.search(s)}
        if not relevant:
            if key.search(context):
                return None  # e.g. a useful description in a different format
            features.append("")
            continue
        if len(relevant) != 1:
            return None
        words, = relevant
        if not practical_feature(words) or not re.search(
                re.escape(name) + r" (?:has|is) ", words, re.I):
            return None
        features.append(words)
    return Options(names, tuple(features))
