"""Ground explicit causes, sequences and agreements in the cited account."""
import re

from app.core.memory.memory_origin import memory_origin
from app.core.proactive.topic_match import content_words


# The model handles meaning and chooses the facts. These common constructions
# also get a deterministic check, including when reading pre-existing digests.
_RELATION = re.compile(
    r"\b(?:because|therefore|hence|consequently|due to|owing to|thanks to|as a result|"
    r"as a consequence|in response to|in order to|to (?:avoid|prevent|ensure)|"
    r"so (?:that|(?:she|he|they|it|I|we)\b)|"
    r"prompt(?:ed|ing)|motivat(?:ed|ing)|caus(?:ed|es|ing)|trigger(?:ed|ing)|"
    r"(?:made|drove|inspired) (?:him|her|them|me|us)|"
    r"(?:led|leading) (?:\w+ )?to|result(?:ed|ing) (?:in|from)|(?:explains|which is) why|"
    r"eliminated|followed by|following|before|after|then|later|next came|subsequently|"
    r"afterwards?)\b|[,;]\s*so\b",
    re.I,
)
# A decision carries its participants and terms. A separate account of
# enjoying the activity cannot supply missing consent or a longer term.
_DECISION = re.compile(
    r"\b(?:agreed (?:to|on)|(?:agreed|decided) (?:that )?(?:we|they)(?:['’]d| would)|"
    r"(?:decided|committed|pledged) to (?:keep|continue|repeat|make)|"
    r"(?:standing|ongoing|mutual) agreement|agreement to|"
    r"(?:made|turned) [^.!?]{1,80}? (?:into )?(?:a|their|our) "
    r"(?:(?:regular|daily|weekly|monthly|shared) )?(?:habit|ritual|routine|tradition))\b", re.I,
)
_DEPENDENT_START = re.compile(
    r"^(?:and\s+)?(?:then|later|subsequently|afterwards?|as a result(?! of\b)|because of that|"
    r"(?:following|after|before) (?:this|that)|(?:that|this) (?:led to|caused))\b", re.I,
)
_PLANNED_DEADLINE = re.compile(
    r"\b(?:before|after) (?:the|an?|my|our|your|her|his|their) \w+"
    r"(?=\s*(?:[.!?]?$|if\b|unless\b))", re.I,
)


def has_explicit_relation(text):
    return bool(_RELATION.search(text))


def reported_exchange(text):
    return bool(_DECISION.search(text) or re.search(r"\b(?:suggested|proposed|offered)\b",
                                                    text, re.I))


def needs_grounding(text):
    return has_explicit_relation(text) or bool(_DECISION.search(text))


def _wording(value):
    return " ".join(value.casefold().split()).rstrip(".!")


def repeats_unanchored_companion(adds, focus, companion):
    """A copy of another note needs more than the speaker and a single topic word.

    An explanation in the model's own words, a stated relationship, or specific
    shared details can identify a contribution without identical phrasing.
    """
    if (_wording(adds.strip(' "')) != _wording(companion.content)
            or has_explicit_relation(companion.content)):
        return False
    shared = content_words(focus.content) & content_words(companion.content)
    shared -= content_words(focus.content.split()[0])
    return len(shared) < 2


def standalone_observation(row):
    text = row.content.strip()
    if (not text or not text[0].isupper() or text[-1] not in ".!"
            or re.match(r"(?:she|he|they|it|this|that)\b", text, re.I)
            or re.search(r"\b(?:I|me|my|we|our|us|you|your)\b", text, re.I)):
        return None
    return dict(text=text, source_ids=[row.id], scope="history", subject=memory_origin(row).subject)


def grounded_relation(claim, sources):
    """Keep the operands, direction, negation, and qualifications together.

    Two individually cited events cannot license an added bridge. Checking
    the complete account also prevents borrowing 'because' from an unrelated
    sentence in the same source. Recording timestamps are never consulted.
    """
    text = claim["text"]
    if not claim.get("relation") and not needs_grounding(text):
        return True
    if _DEPENDENT_START.match(text.strip()):
        return False

    if any(_wording(text) == _wording(source.content) for source in sources):
        return True
    if _DECISION.search(text):
        return False
    # An attributed offer or promise can keep its stated deadline. The speech
    # act checks still run, and the deadline cannot license any other bridge.
    if claim["scope"] == "intention" and len(sources) == 1 and not claim.get("relation"):
        deadline = _PLANNED_DEADLINE.search(text)
        original = _PLANNED_DEADLINE.search(sources[0].content)
        return bool(deadline and original and _wording(deadline[0]) == _wording(original[0])
                    and not has_explicit_relation(_PLANNED_DEADLINE.sub("", text)))
    return False


def ground_draft_claims(claims, offered, focus):
    """Keep good drafts. For an invented bridge, try the cited observations independently."""
    grounded = []
    for claim in claims:
        rows = [offered[mid] for mid in claim["source_ids"]]
        if grounded_relation(claim, rows):
            grounded.append(claim)
            continue
        # A plain historical account can stand on its own. Leave speaker-dependent
        # notes and other scopes to the model. Replacements face all ordinary
        # claim checks before storage, including scope, time, and source eligibility.
        if claim["scope"] != "history":
            return None
        if focus.id in claim["source_ids"] and has_explicit_relation(focus.content):
            rows = [focus]
        for row in rows:
            item = standalone_observation(row)
            if not item or not grounded_relation(item, [row]):
                return None
            if item not in grounded:
                grounded.append(item)
    return grounded if len(grounded) <= 2 else None
