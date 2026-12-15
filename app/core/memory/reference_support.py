"""Conservative checks for explicit credits and model-specific public claims."""

import re

_FORMS = {
    "author": ("wrote", "authored", "written"),
    "translator": ("translated",),
    "composer": ("composed",),
    "director": ("directed",),
    "illustrator": ("illustrated",),
    "designer": ("designed",),
    "performer": ("performed", "recorded", "sang", "sung"),
    "artist": ("painted",),
}
_ROLES = {form: role for role, forms in _FORMS.items() for form in (*forms, role)}
_ROLE = re.compile(r"\b(" + "|".join(_ROLES) + r")\b", re.I)
_SPLIT = re.compile(r"[.!?;\n]+|,\s+(?:but|while|whereas)\s+", re.I)
_UNCERTAIN = re.compile(
    r"\b(?:not|never|no longer|might|maybe|possibly|could|rumou?red|fictional|"
    r"imagined|would|if)\b|n['’]t\b", re.I)
_MODEL = re.compile(r"\b[a-z]+\d+[a-z0-9-]*\b", re.I)
_PREFIX = re.compile(r"^(?:(?:the|a|an|novel|book|film|song|album|track|movie) )+")


def _key(text):
    return _PREFIX.sub("", " ".join(re.findall(r"[^\W_]+", text.casefold())))


def _credit(sentence):
    """Recognize simple active, passive and noun credits. Keep both arguments."""
    match = _ROLE.search(sentence)
    if not match:
        return None
    role = _ROLES[match[0].lower()]
    left = sentence[:match.start()].strip()
    right = sentence[match.end():].strip()
    if match[0].lower() == role:
        of = re.fullmatch(r"of (.+?) (?:is|was) (.+)", right, re.I)
        if of:
            left, right = of[2], of[1]
        elif re.search(r"\b(?:is|was) (?:the )?$", left + " ", re.I):
            left = re.sub(r"\s+(?:is|was)(?: the)?$", "", left, flags=re.I)
            right = re.sub("^of ", "", right, flags=re.I)
        else:
            return None
    elif right.lower().startswith("by "):
        left, right = right[3:], re.sub(r"\s+(?:is|was)$", "", left, flags=re.I)
    if not left or not right:
        return None
    return role, _key(left), _key(right)


def _credits(parts):
    prior = None
    for part in parts:
        source = _credit(part) if not _UNCERTAIN.search(part) else None
        if source:
            role, person, work = source
            if prior and work in {"it", "novel", "book", "film", "song", "track"}:
                yield role, person, prior[2]
            else:
                yield source
        prior = source


def missing_requested_credit(question, passage):
    requested = re.search(r"\bwho (?:wrote|translated|directed|composed|illustrated|"
                          r"designed|performed|recorded|sang|painted)\b", question, re.I)
    if not requested:
        return False
    role = _ROLES[requested[0].lower().split()[-1]]
    title = _key(question[requested.end():].split("?")[0])
    parts = [s.strip() for s in _SPLIT.split(passage) if s.strip()]
    return not any(source == role and (title in {"", "it", "this", "that"} or work == title)
                   for source, _, work in _credits(parts))


def supports_relations(claim, quote, snippet):
    """Veto detectable mismatches. Passing is never sufficient for admission."""
    parts = [s.strip() for s in _SPLIT.split(quote) if s.strip()]
    for sentence in _SPLIT.split(claim):
        models = set(_MODEL.findall(sentence.casefold()))
        if models and not any(models <= set(_MODEL.findall(p.casefold()))
                              and set(re.findall(r"\b\d+\b", sentence))
                              <= set(re.findall(r"\b\d+\b", p)) for p in parts):
            return False
        credit = _credit(sentence)
        if not credit:
            continue
        # A cropped quotation can omit a negation or speculation.
        if not _UNCERTAIN.search(sentence) and any(
            _UNCERTAIN.search(line) for line in _SPLIT.split(snippet)
            if any(part in line and _ROLE.search(part) for part in parts)
        ):
            return False
        exact = any(_key(part) == _key(sentence) for part in parts)
        if not exact and credit not in _credits(parts):
            return False
    return True
