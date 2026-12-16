"""One optional, short-lived question from an encountered public credit."""
from dataclasses import dataclass
from datetime import timedelta
import re

from app.core.infra import timephrase
from app.core.memory.public_knowledge import covered_answer, rows, status
from app.core.memory.public_relations import mentions, named
from app.llm.search.wikidata import Statement


@dataclass(frozen=True)
class Opportunity:
    row: object
    fact: Statement

    def render(self):
        return timephrase.format_memory_block(
            [self.row], header="Optional public catalogue entry (text only)."
        ) + "\nRelated subject (name only): " + self.fact.target


def _used(store, fact):
    for kind in ("open_question", "curiosity_finding"):
        for row in store.iter_by_kind(kind):
            link = (row.metadata or {}).get("relation_parent")
            if isinstance(link, dict) and link.get("target_id") == fact.target_id:
                return True
    return False


def opportunity(store, user, assistant):
    return subject_context(store, user, assistant)[0]


def subject_context(store, user, assistant):
    """Return a fresh offer or flag a repeated credit in the assistant's reply."""
    if not getattr(store, "iter_by_kind", None):
        return None, False
    spent = False
    for row, fact in named(rows(store), user + "\n" + assistant):
        if not row.metadata.get("relation_parent") and not _used(store, fact):
            return Opportunity(row, fact), False
        # A title alone may be an ordinary conversation about the work.
        # Repeating the catalogue pair must not reopen it as an ungrounded cue.
        if mentions(assistant, fact.target) and any(
                mentions(assistant, name) for name in (fact.subject, *fact.aliases)):
            spent = True
    return None, spent


def _repeats_credit(fact, question):
    """A known title can anchor a new question. Rechecking just that credit adds nothing."""
    text = question.casefold()
    names = (fact.subject, *fact.aliases)
    if not any(mentions(text, name) for name in names):
        return False
    for name in (*names, fact.target):
        text = text.replace(name.casefold(), " ")
    # Require some substance beyond the two names and the stated relationship.
    fillers = set("is was did does has the by of as a an who it really actually for".split())
    known = {w[:5] for w in re.findall(r"\w+", fact.snippet.casefold())}
    return not any(word not in fillers and word[:5] not in known
                   for word in re.findall(r"\w+", text))


def follow_up(store, offer, question):
    fact = offer.fact
    # A timestamp on the entry or transcript is never a date of the work.
    if set(re.findall(r"\d+", question)) - set(re.findall(r"\d+", fact.snippet)):
        return None
    if (not mentions(question, fact.target) or _repeats_credit(fact, question)
            or _used(store, fact) or covered_answer(store, question)):
        return None
    parent = store.get(offer.row.id)
    if (not parent or status(parent) != "current"
            or not parent.metadata.get("public_relation")
            or Statement(**parent.metadata["public_relation"]) != fact):
        return None
    return {"relation_parent": {
        "id": parent.id, "statement": fact.statement_id, "revision": fact.revision,
        "target_id": fact.target_id,
        "expires": (timephrase.utcnow() + timedelta(days=3)).isoformat(),
    }}


def parent_current(store, question, *, now=None):
    meta = question.metadata or {}
    if "relation_parent" not in meta:
        return True
    link = meta["relation_parent"]
    if not isinstance(link, dict) or type(link.get("id")) is not int:
        return False
    expires = timephrase.parse_iso(link.get("expires"))
    if not expires or expires <= (now or timephrase.utcnow()):
        return False
    parent = store.get(link["id"])
    if not parent or status(parent, now=now) != "current":
        return False
    fact = (parent.metadata or {}).get("public_relation")
    return bool(fact and not parent.metadata.get("relation_parent")
                and fact["statement_id"] == link.get("statement")
                and fact["revision"] == link.get("revision")
                and fact["target_id"] == link.get("target_id")
                and mentions(question.content, fact["target"]))
