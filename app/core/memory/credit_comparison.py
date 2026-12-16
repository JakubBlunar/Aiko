"""Recheck both roles for the named work in the preceding exchange."""
import re

from app.core.memory.public_relations import named
from app.llm.search.wikidata import intent

_ROLES = {
    "composer": "P86", "performer": "P175",
    "author": "P50", "director": "P57", "creator": "P170",
}
_ALSO = re.compile(
    r"(?:(?:is|was|were|are) (?:that|this|they|he|she|the same person) "
    r"(?:(?:also )?the (?P<role>" + "|".join(_ROLES) + r")(?: too| as well)?))\?", re.I)


def requested(text):
    if not text or len(text) > 90 or not (m := _ALSO.fullmatch(text.strip())):
        return ""
    return m["role"].lower()


class CreditQuestion(str):
    """Attach the adjacent exchange to the local knowledge reader only."""

    def __new__(cls, value, previous, answer):
        instance = super().__new__(cls, value)
        instance.previous = previous
        instance.answer = answer
        return instance


class CreditComparison(str):
    """A verified comparison that the reference reader can quote directly."""


def with_previous(text, history):
    if not requested(text) or len(history) < 2:
        return text
    user, reply = history[-2:]
    if user.role != "user" or reply.role != "assistant" or len(user.content) > 250:
        return text
    if not intent(user.content):
        return text
    return CreditQuestion(text, user.content, reply.content)


def compare(question, rows, limit):
    role = requested(question)
    if not role or limit < 2:
        return ""
    facts = [fact for _, fact in named(rows, question.previous)]
    originals = [f for f in facts if f.supports(question.previous)
                 and f.property_id in _ROLES.values()]
    if len(originals) != 1:
        return ""
    original, = originals
    # A prior guess, negation, or partial credit cannot identify the person.
    if re.sub(r"[*_]", "", question.answer.strip()) != original.snippet:
        return ""
    targets = [f for f in facts if f.subject_id == original.subject_id
               and f.revision == original.revision and f.property_id == _ROLES[role]]
    if len(targets) != 1 or original.property_id == _ROLES[role]:
        return ""
    target, = targets
    if original.target_id == target.target_id:
        return CreditComparison(
            f"Yes, Wikidata also credits {original.target} as the {role} of {original.subject}."
        )
    if original.target.casefold() == target.target.casefold():
        return CreditComparison(
            "The names match, but Wikidata has separate entries for those two credits."
        )
    return CreditComparison(f"Wikidata lists someone else as the {role}, {target.target}.")


def followup(text, knowledge, recent, prior):
    role = requested(text)
    if not role:
        return ""
    if isinstance(knowledge, CreditComparison):
        return str(knowledge)
    if ((recent and (q := intent(recent[0])) and q[0] in _ROLES.values())
            or (prior or "").startswith("MusicBrainz lists ")):
        return f"I don't have enough to confirm the {role} credit."
    return ""
