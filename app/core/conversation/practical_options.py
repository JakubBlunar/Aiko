"""Let the ordinary choice pass weigh two descriptions without embellishing either."""
from dataclasses import dataclass
import re

from app.core.memory.activity_reports import place_label, practical_feature

_PAIR = re.compile(r", (the [\w-]+(?: [\w-]+){0,4}) or (the [\w-]+(?: [\w-]+){0,4})\?$", re.I)
_PREVIOUS_CHOICE = re.compile(
    r"Which (?:would|do) you (?:suggest|recommend|choose|pick)(?: for [\w -]{1,35})?", re.I)
_SUGGEST = re.compile(
    r"(?:(?:I['’]d|I would) (?:pick|choose|try|go with|go for|suggest|recommend|lean toward)"
    r"|(?:let['’]s|maybe) (?:try|go with)|how about|what about|maybe|try|go with|"
    r"my pick is|I vote for|I recommend|I suggest|I['’]m leaning toward) ", re.I)


def _opening(suggestion, name):
    """Keep Aiko's phrasing only if it adds no claims or changes the chosen option."""
    if not isinstance(suggestion, str) or len(suggestion) >= 85:
        return ""
    plain = suggestion.strip().rstrip(".!?")
    if not plain or plain.casefold() == name.casefold():
        return name[0].upper() + name[1:] + "."
    lead = _SUGGEST.match(plain + " ")
    if not lead or plain[lead.end():].casefold() not in ("", name.casefold()):
        return ""
    words = lead[0]
    ask = "?" in suggestion or re.match("(?:How|What) about ", words, re.I)
    return words[0].upper() + words[1:] + name + ("?" if ask else ".")


def _lead(text):
    match = _SUGGEST.match(text.replace("’", "'"))
    return match[0].casefold() if match else ""


def _label(text):
    return text.strip().casefold().removeprefix("the ")


@dataclass(frozen=True)
class Options:
    names: tuple[str, str]
    features: tuple[str, str]

    def material(self, request):
        left, right = self.features
        return (f"{left or 'Unknown'}\n{right or 'Unknown'}\n{request}\n"
                'Return {"aim":"their explicit wish","fit":"what helps vs what opposes it",'
                '"pick":"exact option name or null","suggest":"opening words BEFORE the name, '
                'or empty to lead with it"}. '
                'Follow their wish even if unusual. No supporting detail? Pick null.')

    def reply(self, result, recent=()):
        pick = result.get("pick") if isinstance(result, dict) else None
        selected = _label(pick) if isinstance(pick, str) else ""
        for name, feature in zip(self.names, self.features, strict=True):
            if not feature:
                continue
            # The model may select the described part by its complete name.
            # Accept that exact subject and keep the same scope in the reply.
            part = re.match(r"^(The ([\w -]+?) (?:of|to) " + re.escape(name)
                            + r") (?=has |is )", feature, re.I)
            if selected != _label(name) and not (part and selected == _label(part[1])):
                continue
            opening = _opening(result.get("suggest"), name)
            original = feature.rstrip(".!")
            if feature.casefold().startswith(name.casefold() + " "):
                predicate = feature[len(name):].rstrip(".!")
                if not opening:
                    opening = f"How about {name}?"
                feature = "It" + re.sub("^ is ", "’s ", predicate)
            elif part:
                feature = f"Its {part[2]} " + feature[part.end():]
            if not opening:
                opening = f"I’d lean toward {name}."
            lead = _lead(opening)
            repeated = (any(_lead(line) == lead for line in recent) if lead else
                        any(re.match(r"The [\w -]+\. It", line) for line in recent))
            if repeated and not any("my pick." in line for line in recent):
                return f"{original}. That would be my pick."
            return f"{opening} {feature.rstrip('.!')}."
        if any(re.match("I['’]m not sure which would suit you better", line) for line in recent):
            return f"I don’t have enough to choose between {self.names[0]} and {self.names[1]}."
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
    # An earlier question about this pair adds no description. Still check
    # any statements the speaker made alongside that question.
    statements = []
    for text in previous:
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            pair = _PAIR.search(sentence)
            if (pair and pair.groups() in (names, names[::-1])
                    and _PREVIOUS_CHOICE.fullmatch(sentence[:pair.start()])):
                continue
            statements.append(sentence)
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
