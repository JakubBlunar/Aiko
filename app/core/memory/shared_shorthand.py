"""K106: explicitly negotiated meanings, stored through MemoryStore.

These are contextual definitions, never prompts to bring a subject up. Every
read rechecks original message revisions; generic RAG must not bypass scope.
"""
from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import replace

from app.core.concepts.concept_support import revision_hash
from app.core.infra import timephrase
from app.core.memory.echo_detector import tokens

log = logging.getLogger("app.conversation_patterns")
PATTERN_KINDS = frozenset({"shared_term", "strategy"})
EXTRACTION_RULE = """
K106 optional shared definitions: only after explicit USER adoption, a memory
may have kind 'shared_term' and a 'shorthand' object:
The kind catalogue additionally permits 'shared_term' only with this structure.
{term: str, meaning: str, definition: {message_id: int, quote: str},
 adoption: {message_id: int, quote: str}, scope: 'session'|'relationship'|str,
 expires_on: 'YYYY-MM-DD' or null, scope_quote: str or ''}.
Copy meaning literally from the definition, and term from definition or adoption. Adoption must
be the user's explicit naming statement or direct agreement to the immediately
preceding assistant definition. A suggestion, question, joke or silence is not
adoption. Default to session scope. A relationship-wide meaning needs the user's
explicit 'always' or 'from now on'; an activity scope must appear literally in
the user's scope_quote. Omit dates without an exact stated ISO expiry date.
For correction, record the new adopted meaning. An explicit personal definition
of a private label ("by X I mean Y") can establish its meaning in this chat
even without an earlier definition. Cite that user line for both fields. Leave
ordinary clarifications and guesses out. For explicit retirement, set
meaning to '' and cite the user's 'stop calling' / 'don't call' statement as
definition and adoption. Do not convert a declined name into a definition.
Set optional revises_memory_id to a listed shared-term memory when correcting
or retiring it; its established scope is inherited without broadening it.
These entries share the existing memory count/output budget; emit none when
the exchange does not establish a useful shared meaning.
"""

COMPACT_RULE = """
For an ordinary new name put the short entry in the top-level shared_names array, e.g.
{"term":"blue pass","meaning":"silent sorting","definition_id":12,"adoption_id":13}.
Copy the two strings exactly and use the real numbered messages. A naming agreement
establishes a definition. Scheduling the named activity requires separate evidence.
Omit duplicate ordinary memories for the same definition.
"""
_NONLITERAL = re.compile(
    r"\b(?:role.?play|hypothetical|pretend|imagine|fictional|in (?:this|our|the) "
    r"(?:metaphor|analogy))\b", re.I)
_ADOPT = re.compile(r"\b(?:let'?s (?:always )?call|we(?:'ll| will) call|call (?:it|this|that)|"
                    r"by .{1,60} (?:I|we) mean|means?|rename)\b", re.I)
_NO = re.compile(r"\b(?:no|not|never|don'?t|do not|stop)\b", re.I)
_RETIRE = re.compile(r"\b(?:stop calling|don'?t call|do not call)\b", re.I)
_YES = re.compile(r"^(?:yes|yeah|yep|agreed|exactly|deal|sounds good|let'?s use that)\b", re.I)
_NEW_OBJECT = re.compile(r"\b(?:book(?:ed)?|reserv(?:e|ed)|bought|rented|ordered)\s+"
                         r"(?:(?:us|me|them)\s+)?an?\s+$", re.I)


def source_receipt(row, quote):
    return {"message_id": row.id, "session_id": row.session_id, "role": row.role,
            "quote": quote, "revision": revision_hash([row.role, row.content, row.session_id])}


def sources_current(metadata, db):
    sources = metadata.get("sources", [])
    if not sources or db is None:
        return False
    for source in sources:
        row = db.get_message_row(source["message_id"])
        if row is None or source["revision"] != revision_hash(
            [row.role, row.content, row.session_id],
        ):
            return False
    return True


def admit_shorthand(candidate, rows, context_rows=(), *, session_key, owner,
                     memories=None, db=None, rejections=None):
    def reject(reason):
        if rejections is not None:
            rejections.append(reason)
        return None

    value = candidate.get("shorthand")
    if not isinstance(value, dict):
        return reject("payload_shape")
    offered = {row.id: row for row in [*context_rows, *rows] if row.session_id == session_key}

    def citation(field):
        item = value.get(field, {})
        if not isinstance(item, dict) or type(item.get("message_id")) is not int:
            raise ValueError("citation")
        row = offered.get(item["message_id"])
        quote = item.get("quote")
        if (row is None or not isinstance(quote, str) or not 3 <= len(quote) <= 500
                or quote not in row.content or _NONLITERAL.search(row.content)):
            raise ValueError("quote")
        return row, quote

    try:
        definition, quote = citation("definition")
        adopter, agreement = citation("adoption")
        term, meaning = value.get("term"), value.get("meaning")
        if (not isinstance(term, str) or not 2 <= len(term) <= 60
                or not isinstance(meaning, str) or len(meaning) > 180
                or adopter.role != "user" or adopter.id not in {row.id for row in rows}
                or term.casefold() not in (quote + " " + agreement).casefold() or "?" in agreement):
            return reject("definition_or_adoption_invalid")
        retired = not meaning and bool(_RETIRE.search(agreement))
        if not retired:
            if not meaning or meaning not in quote or _NO.search(agreement):
                return reject("meaning_or_negated_adoption")
            if definition.role == "assistant":
                previous = max((i for i in offered if i < adopter.id), default=0)
                explicit_name = term.casefold() in agreement.casefold() and _ADOPT.search(agreement)
                qualified = re.search(r"\b(?:but|except|rather)\b", agreement, re.I)
                accepts_name = _YES.search(agreement) and _ADOPT.search(quote) and not qualified
                if previous != definition.id or not (accepts_name or explicit_name):
                    return reject("direct_agreement_missing")
            elif definition.id != adopter.id or not _ADOPT.search(agreement):
                return reject("explicit_naming_missing")
        scope = value.get("scope", "session")
        scope_quote = value.get("scope_quote", "")
        prior_scope = None
        revises = value.get("revises_memory_id")
        if revises is not None:
            prior = memories.get(revises) if memories is not None and type(revises) is int else None
            prior_scope = (prior.metadata or {}).get("shared_shorthand", {}) if prior else {}
            if (not prior_scope or prior_scope.get("owner") != owner
                    or prior_scope.get("term", "").casefold() != term.casefold()
                    or not sources_current(prior_scope, db)):
                return reject("prior_definition_invalid")
            scope = prior_scope["scope"]
        if scope != "session" and prior_scope is None:
            if (not isinstance(scope, str) or not 2 <= len(scope) <= 60
                    or not isinstance(scope_quote, str) or not scope_quote
                    or scope_quote not in adopter.content):
                return reject("scope_not_cited")
            if scope == "relationship":
                if not re.search(r"\b(?:always|from now on)\b", scope_quote, re.I):
                    return reject("relationship_scope_not_adopted")
            elif not re.search(r"\b" + re.escape(scope) + r"\b", scope_quote, re.I):
                return reject("activity_scope_not_literal")
        expiry = value.get("expires_on")
        if expiry is not None:
            from datetime import date

            expiry = date.fromisoformat(expiry).isoformat()
            if not re.search(r"\b(?:until|before) " + re.escape(expiry), adopter.content, re.I):
                return reject("expiry_not_cited")
        elif prior_scope is not None:
            expiry = prior_scope.get("expires_on")
        if timephrase.has_relative_deictic(term + " " + meaning):
            return reject("relative_time")
        metadata = {"version": 1, "owner": owner, "term": term, "meaning": meaning,
                    "scope": scope, "expires_on": expiry, "retired": retired,
                    "revises_memory_id": revises,
                    "sources": [source_receipt(definition, quote),
                                source_receipt(adopter, agreement)]}
        content = (f"Shared term {term!r}: {meaning}" if meaning
                   else f"Retired shared term {term!r}.")
        return {**candidate, "content": content, "kind": "shared_term", "provenance": "stated",
                "source_message_id": adopter.id, "temporal_type": "durable",
                "metadata": {"shared_shorthand": metadata,
                             "source_message_ids": sorted({definition.id, adopter.id}),
                             "admission_key": revision_hash(["shared_term", owner, metadata])}}
    except (ValueError, TypeError, AttributeError) as error:
        return reject(str(error) if str(error) in {"citation", "quote"} else "invalid_payload")


def _meaning_words(text):
    # A reference can name the same conversational object in different words.
    words = {word.removesuffix("s") for word in tokens(text)}
    if words & {"thought", "idea", "notion"}:
        words.add("idea")
    return words - {"place", "thing", "something", "leave", "keep", "make", "take"}


def _reference(term, meaning, text):
    """Return the full name, a supported shortened name or no candidate."""
    parts = term.casefold().split()
    full = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)
    for match in full.finditer(text):
        if re.search(r"\b(?:wipe|wash|paint|repair|move|clean|dust|sand|polish|scrub)"
                     r"(?:d|ed|ing)? (?:the|our|my|a) $", text[:match.start()], re.I):
            continue
        if (not _NEW_OBJECT.search(text[:match.start()])
                or not re.match(r"\s+(?:for|at|from)\s+\w", text[match.end():], re.I)):
            return term.casefold()
    if not parts:
        return ""
    head = parts[-1]
    short = re.compile(r"\b(?:the|our)\s+" + re.escape(head) + r"\b", re.I)
    anchors = _meaning_words(meaning) - _meaning_words(term)
    for clause in re.split(r"[.!?;\n]", text):
        overlap = anchors & _meaning_words(clause)
        if overlap and full.search(clause):
            return term.casefold()
        if len(parts) > 1 and head in tokens(term) and overlap and short.search(clause):
            return head
    return ""


_ORIGIN = re.compile(
    r"\b(?:who (?:first |originally )?(?:suggested|proposed|named|coined|came up with)"
    r"|whose (?:idea|name) was|did (?:I|you) (?:suggest|name|propose|come up with))\b", re.I,
)


def _naming_record(rows, db, current, key, owner):
    """Find an explicit naming in this same scope, separate from a redefinition."""
    unknown = "The record here doesn't establish who suggested the name. Leave that open."
    found = {}
    for row in rows:
        value = (row.metadata or {}).get("shared_shorthand", {})
        if (value.get("owner") != owner or row.source_session != current.source_session
                or (value.get("term", "").casefold(), value.get("scope")) != key):
            continue
        if (value.get("retired") or not sources_current(value, db)
                or (value.get("expires_on") or "9999-12-31") <= timephrase.now().date().isoformat()
                or len(value["sources"]) != 2):
            return unknown
        definition, adoption = value["sources"]
        if value.get("revises_memory_id"):
            continue
        original = db.get_message_row(definition["message_id"])
        if (original is None or original.session_id != current.source_session
                or original.role not in {"assistant", "user"}
                or not re.match(r"^(?:let['’]s (?:always )?call|call (?:it|this|that))\b",
                                original.content.strip(), re.I)
                or key[0] not in definition["quote"].casefold()):
            continue
        accepted = db.get_message_row(adoption["message_id"])
        if (accepted and accepted.id == row.source_message_id and accepted.role == "user"
                and accepted.session_id == original.session_id):
            found[original.id] = (original.role, row.id)
    if len(found) != 1:
        return unknown
    role, mid = next(iter(found.values()))
    speaker = ("You (Aiko) proposed the name and the user agreed" if role == "assistant"
               else "The person you're talking to proposed the name")
    return f"Naming record (memory:{mid}): {speaker}. Distinguish that from its meaning now."


def shorthand_hits(memories, db, rag, *, user_text, session_key, owner, activity=""):
    if memories is None or db is None or rag is None:
        return []
    rows = memories.list_recent(limit=256, kind="shared_term")
    # Order by actual adoption, not pinned display order or extraction time.
    rows.sort(key=lambda m: int(m.source_message_id or 0), reverse=True)
    seen = set()
    preferred = {}
    hits = []
    short_forms = {}
    for row in rows:
        value = (row.metadata or {}).get("shared_shorthand", {})
        term = value.get("term", "")
        scope = value.get("scope", "session")
        if (value.get("owner") != owner or not term
                or (scope == "session" and row.source_session != session_key)):
            continue
        if scope not in {"session", "relationship"} and not re.search(
            r"\b" + re.escape(scope) + r"\b", activity + " " + user_text, re.I,
        ):
            continue
        key = (term.casefold(), scope)
        if key in seen:
            continue
        seen.add(key)
        priority = (2 if scope == "session" else 0 if scope == "relationship" else 1)
        preferred[term.casefold()] = max(preferred.get(term.casefold(), -1), priority)
        retired = value.get("retired")
        asks = re.fullmatch(rf"what does (?:our |the )?{re.escape(term)} mean\?",
                            user_text.strip(), re.I)
        if (not sources_current(value, db) or (retired and not asks)
                or (value.get("expires_on") or "9999-12-31")
                <= timephrase.now().date().isoformat()):
            continue
        reference = _reference(term, value["meaning"], user_text)
        if not reference:
            continue
        if reference != term.casefold():
            short_forms[str(row.id)] = reference
        hit = rag._memory_to_hit(row, score=1.0)
        text = (f"Agreed meaning ({scope}; memory:{row.id}): {term!r} means "
                f"{value['meaning']!r}. Use only if the speaker means it that way here. "
                "If it fits, follow what they want to do with the thing they mentioned. "
                "A literal use can stand on its own.")
        if retired:
            text = (f"Retired name (memory:{row.id}): {term!r}. They explicitly stopped "
                    "using this name. The only known fact is that the name fell out of use. "
                    "Answer briefly without adding a current meaning or sentiment.")
        if not retired and _ORIGIN.search(user_text) and reference == term.casefold():
            text = (f"Current agreed meaning ({scope}; memory:{row.id}): "
                    f"{term!r} means {value['meaning']!r}. "
                    + _naming_record(rows, db, row, key, owner))
        hit.record = replace(hit.record, content=text)
        hit.memory_provenance = "validated_pattern"
        hits.append(hit)
    # A local definition wins over a relationship-wide one; equal-scope
    # ambiguity stays visible as no usable meaning instead of two assertions.
    by_term = {}
    for hit in hits:
        value = memories.get(int(hit.record.id)).metadata["shared_shorthand"]
        priority = (2 if value["scope"] == "session" else
                    0 if value["scope"] == "relationship" else 1)
        term = value["term"].casefold()
        old = by_term.get(term)
        if old is None or priority > old[0]:
            by_term[term] = (priority, hit)
        elif priority == old[0]:
            by_term[term] = (priority, None)
    selected = [item[1] for term, item in by_term.items()
                if item[1] is not None and item[0] == preferred[term]]
    counts = Counter(short_forms[h.record.id] for h in selected if h.record.id in short_forms)
    exact = [h for h in selected if h.record.id not in short_forms]
    shortened = [h for h in selected if h.record.id in short_forms
                 and counts[short_forms[h.record.id]] == 1
                 and short_forms[h.record.id] not in by_term]
    return (exact + shortened)[:2]


def fresh_activity(host, user_text):
    reader = getattr(host, "conversation_situation_snapshot", None)
    if not callable(reader):
        return ""
    snapshot = reader(user_text=user_text)
    state = getattr(snapshot, "inferred", None)
    if (state is None or getattr(snapshot, "inferred_stale", True)
            or not getattr(snapshot, "world_compatible", False)
            or getattr(state, "status", "") != "active"):
        return ""
    return str(getattr(state, "shared_activity", "") or "")
