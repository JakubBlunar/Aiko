"""Scope a specific publication or software release without treating a date as a version."""
from dataclasses import dataclass
import re


_ORDINALS = (
    "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth",
    "tenth", "eleventh", "twelfth",
)
_LABEL = re.compile(
    r"\b(?:(edition|version|v)\s*(\d+(?:\.\d+)*)\b(?!\.\d)"
    r"|(\d+(?:\.\d+)*)(?:st|nd|rd|th)?[ -]+(edition|version)\b"
    r"|(" + "|".join(_ORDINALS) + r")[ -]+(edition|version)\b)", re.I,
)
_CHANNEL = re.compile(r"\b(alpha|beta|stable|preview)\b", re.I)
_RELEASE = re.compile(r"\b(?:release|build|version|v\d+)\b", re.I)
_BARE = re.compile(r"(?:alpha |beta |stable |preview )?(\d+(?:\.\d+)*)"
                   r"(?:[ -](?:alpha|beta|stable|preview))?", re.I)


@dataclass(frozen=True)
class Scope:
    family: str = ""
    number: str = ""
    channel: str = ""
    ambiguous: bool = False

    def applies(self, source):
        if self.ambiguous or source.ambiguous:
            return False
        if self.number and self.number != source.number:
            return False
        if self.family and source.family and self.family != source.family:
            return False
        if self.channel:
            return self.channel == source.channel
        return not self.number or source.channel in ("", "stable")


def scope(text, *, metadata=False):
    labels = set()
    text = text or ""
    for match in _LABEL.finditer(text):
        family = (match[1] or match[4] or match[6]).lower()
        number = match[2] or match[3] or str(_ORDINALS.index(match[5].lower()) + 1)
        labels.add(("version" if family == "v" else family, number))
    if metadata and not labels and (bare := _BARE.fullmatch(text.strip())):
        labels.add(("", bare[1]))
    channels = ({s.lower() for s in _CHANNEL.findall(text)}
                if labels or metadata or _RELEASE.search(text) else set())
    if len(labels) > 1 or len(channels) > 1:
        return Scope(ambiguous=True)
    family, number = next(iter(labels), ("", ""))
    return Scope(family, number, next(iter(channels), ""))


def matches_finding(requested, version, content):
    if not (requested.number or requested.channel or requested.ambiguous):
        return True
    label = scope(str(version or ""), metadata=True)
    claim = scope(content)
    if claim.ambiguous or label.ambiguous:
        return False
    if (claim.number and label.number and claim.number != label.number
            or claim.family and label.family and claim.family != label.family
            or claim.channel and label.channel and claim.channel != label.channel):
        return False
    return requested.applies(Scope(label.family or claim.family, label.number or claim.number,
                                   label.channel or claim.channel))
