"""Conservative check for explicit action order in cross-topic identity claims."""
import re

_ORDER = re.compile(r"\b(?:before|after|followed by|then|prior to|precedes?|"
                    r"as a prerequisite (?:to|for)|as a prerequisite)\b", re.I)
_UNCERTAIN = re.compile(
    r"\b(?:never|not|no|if|might|maybe|could|would|perhaps|instead|plans?|planned|"
    r"hopes?|wants?|intends?|intended|going to|will|used to|no longer)\b|n't\b|[?\"“]", re.I)
_STOP = frozenset(("the and with that this their his her for from first always often usually "
                   "typically regularly frequently tends likes prefers every routine each "
                   "having have has they she him out into").split())


def has_order(text):
    return bool(_ORDER.search(text or ""))


def _anchors(side):
    side = re.sub(r"^\s*(?:in )?cluster\s*\[\d+\],?\s*", "", side, flags=re.I)
    words = re.findall(r"[a-z]{3,}", side.casefold())
    return {re.sub(r"ing$|(?<=ch)es$|ed$|s$", "", w) for w in words if w not in _STOP}


def _links(text):
    for clause in re.split(r"(?<=[.!?;])\s+|\n|(?<!\w)'|'(?!\w)", text or ""):
        markers = list(_ORDER.finditer(clause))
        for index, marker in enumerate(markers):
            left = clause[markers[index - 1].end() if index else 0:marker.start()]
            right = clause[marker.end():markers[index + 1].start()
                           if index + 1 < len(markers) else None]
            if not left.strip() and "," in right:
                right, left = right.split(",", 1)
            a, b = _anchors(left), _anchors(right)
            if marker.group().lower() == "after":
                a, b = b, a
            yield a, b, clause


def supported_order(claims, sources):
    """Both actions must occur in order within one reported observation.

    A vocabulary check, not an inference from timestamps, cluster proximity
    or a complete test of entailment. Unmatched paraphrases can be withheld.
    """
    required = [(a, b) for claim in claims for a, b, _ in _links(claim)]
    if not required:
        return True
    pairs = [(a, b) for source in sources for a, b, clause in _links(source)
             if not _UNCERTAIN.search(clause)]
    return all(a and b and any(a <= left and b <= right for left, right in pairs)
               for a, b in required)


def identity_issue(claims, sources):
    if not supported_order(claims, sources):
        return "unsupported_action_order"
    # Separate one-time intentions don't establish an identity even without
    # an explicit ordering word in the generated abstraction.
    if sources and all(
        re.search(r"\b(?:plans?|intends?|wants?|hopes?) to\b", source, re.I)
        and not re.search(r"\b(?:regularly|usually|every|always|often)\b", source, re.I)
        for source in sources
    ):
        return "only_intentions"
    return None
