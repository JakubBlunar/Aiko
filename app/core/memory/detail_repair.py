"""One optional check of a concrete, uncertain detail on a returning activity."""
from __future__ import annotations

import json
import logging
import re

from app.core.concepts.hypothesis_expression import direct_questions
from app.core.conversation.delivery import QUESTION_RECEIPTS, question_delivery
from app.core.infra import timephrase
from app.core.memory.fact_check_queue import claim_revision
from app.core.memory.memory_origin import memory_origin
from app.core.memory.shared_shorthand import source_receipt
from app.core.rag.archive_callback import current

# A single editable noun phrase, with its owner, action and purpose kept intact.
# Complex episodes and personal losses are outside this repair lane.
_VERB = r"(?P<verb>used|chose|picked|packed|preferred)"
_VALUE = r"(?P<value>[\w'-]+(?: [\w'-]+){0,4}?)"
_SCOPE = r"(?P<scope>(?:for|on|in) [\w'-]+(?: [\w'-]+){0,9})"
_DETAIL = re.compile(rf"(?P<actor>[\w'-]+) {_VERB} {_VALUE} {_SCOPE}[.!]?", re.I)
_QUESTION = re.compile(rf"Was it {_VALUE} you {_VERB} {_SCOPE}\?", re.I)
_SELF_CORRECTION = re.compile(r"\s*(?:[,.;\u2013\u2014]| - )\s*(?:sorry,? )?i meant\s+", re.I)
_HEDGE = re.compile(r"^(?:maybe|perhaps|possibly|probably|i (?:think|guess)(?: it was)?)\s+", re.I)
_DOUBT = re.compile(r"[?.!,]\s*i (?:really )?(?:don't remember|can't remember|am not sure|"
                    r"don't know)[.!]?$", re.I)
_PRACTICAL = re.compile(
    r"\b(?:sketchbooks?|notebooks?|drawings?|paintings?|posters?|prints?|albums?|collages?|"
    r"quilts?|costumes?|patterns?|pottery|models?|recipes?|bakes?|recordings?|demos?|"
    r"mixes|playlists?|gardens?|planters?|layouts?|animations?|renders?|prototypes?)\b", re.I)
_SENSITIVE = re.compile(
    r"\b(?:death|died|late|lost|loss|grie\w*|funeral|memorial|bereav\w*|illness|diagnos\w*|"
    r"hospital|therapy|medicat\w*|abuse|trauma\w*|divorce|miscarriage|private|secret|"
    r"debt|password|treatment|cancer|addiction|injur\w*|surgery)\b", re.I)
_UNCERTAIN = re.compile(r"\b(?:maybe|perhaps|probably|either|or|possibly|guess|think|unsure|"
                        r"might|sometimes|unless|except|if|instead|not sure|don't know)\b", re.I)
_PREFIX = "Optional memory check: "


def offer(row, display_name, turn):
    if row is None or row.kind not in {"fact", "event", "preference"}:
        return None
    meta = row.metadata or {}
    origin = memory_origin(row)
    if (row.confidence >= .5 or row.salience < .65 or row.pinned or meta.get("memory_repair_ask")
            or origin.subject != "user" or origin.domain != "conversation"
            or origin.mode not in {"observation", "declaration"}
            or any(meta.get(key) for key in ("follow_through", "contextual_relation",
                                             "observation", "moment_evidence", "image_evidence"))
            or not _PRACTICAL.search(row.content)
            or _SENSITIVE.search(row.content + " " + turn) or _UNCERTAIN.search(row.content)):
        return None
    match = _DETAIL.fullmatch(row.content)
    if (not match or match["actor"].casefold() != display_name.casefold()
            or re.search(r"\b(and|but|although|because|without|instead)\b", row.content, re.I)):
        return None
    return {"repair_revision": claim_revision(row), "source_id": f"repair:{row.id}",
            "question": f"Was it {match['value']} you {match['verb']} {match['scope']}?",
            "detail": match["value"], "scope": match["scope"]}


def render(spec):
    return (_PREFIX + spec["question"] + "\nYou are unsure of this detail. "
            "Ask only if its answer would help them now. If they already supplied it or moved on, "
            "leave the question alone and follow their story.")


def offered_question(block, prompt):
    return (block.splitlines()[0][len(_PREFIX):]
            if block.startswith(_PREFIX) and block in prompt else "")


def choose_reply(client, messages, question, *, model, options, stop_event):
    contract = ('Decide from their newest message, even if a previous plan was different. '
                'Return JSON with "focus" (what matters to them right now), then "ask" '
                '(true only when checking the unanswered detail helps that focus). '
                'When false, include "reply", one warm sentence about a concrete detail '
                'in their current story. Finish the sentence there. Omit questions, '
                'earlier plans and the optional memory detail. '
                'If they already answered, or are telling you about an achievement, '
                'let them have that moment and leave the old question alone.')
    head, *rest = messages
    try:
        raw = "".join(client.chat_stream(
            [{**head, "content": head["content"] + "\n\n" + contract}, *rest],
            model=model, options=options, format_json=True, stop_event=stop_event,
            surface="memory_repair_choice"))
        if stop_event.is_set() or client.last_usage.done_reason != "stop":
            return ""
        fields = json.loads(raw)
        if fields.get("ask") is True:
            return question
        if fields.get("ask") is False and isinstance(fields.get("reply"), str):
            return fields["reply"].strip()
    except Exception:
        logging.getLogger(__name__).debug("Memory check decision unavailable", exc_info=True)
    return ""


def asked_question(payload, text):
    # An unrelated question about today's project can share all its nouns.
    # Only the historical check chosen for this exact row can bind a fragment.
    return next((q for q in direct_questions(text)
                 if q.casefold() == payload["question"].casefold()), "")


def unresolved_text(row):
    meta = getattr(row, "metadata", None) or {}
    ask = meta.get("memory_repair_ask") or {}
    if ask and ask.get("statement") == row.content and not meta.get("memory_repair"):
        detail = _DETAIL.fullmatch(row.content)
        name = detail["value"].split()[-1] if detail else "detail"
        return f"The original {name} {ask['scope']} is still open."
    return ""


def project_scoped_hits(hits, turn):
    """Keep adjacent project details available for comparisons and explicit references."""
    if re.search(r"\b(both|other|compare|compared|comparison|similar|different|between|"
                 r"ideas?|suggest\w*|examples?|alternatives?|inspiration)\b", turn, re.I):
        return hits
    words = " " + " ".join(re.findall(r"[\w'-]+", turn.casefold())) + " "

    def project(statement):
        scope = statement["scope"].casefold().split()[1:]
        name = " ".join(scope[1:] if scope[0] in {"my", "the", "a", "an"} else scope)
        return name, (statement["verb"].lower(), statement["value"].split()[-1].lower(), scope[-1])

    # Require the person to actually name the unresolved project. A match on
    # its generic noun alone ("sketchbook") cannot identify one of two books.
    scopes = set()
    for hit in hits:
        if hit.detail_open and (statement := _DETAIL.fullmatch(hit.text)):
            named, key = project(statement)
            if " " in named and f" {named} " in words:
                scopes.add((statement["actor"].casefold(), key))
                scopes.add(("i", key))
    if not scopes:
        return hits
    kept = []
    for hit in hits:
        statement = _DETAIL.fullmatch(hit.text) if hit.source in {"memory", "message"} else None
        if statement:
            named, key = project(statement)
            actor = statement["actor"].casefold()
            if hit.source == "message" and getattr(hit.record, "role", None) != "user":
                actor = ""
            if ((actor, key) in scopes and named and f" {named} " not in words
                    and not hit.memory_pinned):
                continue
        kept.append(hit)
    return kept


def original_answers(db, row):
    source = db.get_message_row(row.source_message_id) if row.source_message_id else None
    old = _DETAIL.fullmatch(row.content)
    if source and source.role == "user" and source.session_id == row.source_session and old:
        return any(_answer_value(old, sentence, "", False)
                   for sentence in re.split(r"(?<=[.!?])\s+", source.content))
    return False


def leave_alone(row, turn):
    if row is None:
        return False
    meta = row.metadata or {}
    return (bool(meta.get("memory_repair_ask") and not meta.get("memory_repair")) or
            row.confidence < .5 and bool(_SENSITIVE.search(row.content + " " + turn)))


def record_ask(host, cue, assistant_id):
    db, store = host._chat_db, host._memory_store
    message = db.get_message_row(assistant_id) if assistant_id else None
    if not message or message.role != "assistant" or message.session_id != host.session_key:
        return False
    question = asked_question(cue.payload, message.content)
    if not question:
        return False
    ask = {"question": question, "scope": cue.payload["scope"],
           "session_id": message.session_id, "message_id": message.id,
           "cue_id": cue.id, "competing": len(direct_questions(message.content)) != 1}
    row = store.get(cue.payload["memory_id"])
    if not row:
        return False
    ask["statement"] = row.content
    if (row.metadata or {}).get("memory_repair_ask") == ask:
        saved = row
    else:
        saved = store.update(row.id, expected_claim_revision=cue.payload["repair_revision"],
                             metadata={"memory_repair_ask": ask}, metadata_merge=True)
    if saved is None:
        return False
    pool = host._cue_pool_store()
    return pool.mark_asked(cue.id, references={"asked_session_id": message.session_id,
                                               "asked_message_id": message.id,
                                               "asked_revision": claim_revision(saved)})


def _answer_value(old, body, question, delivered):
    # A complete self-report can identify the object itself, including when a
    # second question was asked. A fragment depends on one delivered question.
    body = body.strip().rstrip(".!").strip()
    body = re.sub(r"^(?:actually|no|yes|yep|yeah)[, ]+", "", body, flags=re.I)
    if _UNCERTAIN.search(body) or _SENSITIVE.search(body):
        return ""
    full = _DETAIL.fullmatch(body)
    if full:
        if (full["actor"].casefold() == "i" and full["verb"].casefold() == old["verb"].casefold()
                and full["scope"].casefold() == old["scope"].casefold()):
            return full["value"]
        return ""
    if not delivered:
        return ""
    if body.casefold() in {"yes", "yep", "yeah", "exactly", "that's right"}:
        return old["value"] if old["value"].casefold() in question.casefold() and not re.search(
            r"\b(or|not|what|which|why|how)\b", question, re.I) else ""
    value = re.sub(r"^(?:it was|it is|i used) ", "", body, flags=re.I)
    # "It was waxed cotton, not linen" replaces the named material while
    # retaining the rest of the original noun phrase ("thread").
    phrase = r"[\w]+(?:[ -][\w]+){0,3}"
    restatement = rf"(?:(?:it was|it is|i {re.escape(old['verb'])}) )?"
    contrast = (re.fullmatch(rf"(?P<after>{phrase}), not (?P<before>{phrase})", value, re.I)
                or re.fullmatch(rf"not (?P<before>{phrase})\s*(?:[,.\u2013\u2014]| - )\s*"
                                rf"{restatement}(?P<after>{phrase})", value, re.I))
    if contrast:
        before, after = contrast["before"], contrast["after"]
        if re.search(r"\b(for|the|other|on|in|but|never|hers|his|their|and|it|is|was|"
                     r"something|anything|else|different|remember|unknown)\b", after, re.I):
            return ""
        old_value = old["value"]
        if not (old_value.casefold() == before.casefold()
                or old_value.casefold().startswith(before.casefold() + " ")):
            return ""
        suffix = old_value[len(before):]
        value = after if after.casefold().endswith(suffix.casefold()) else after + suffix
    head = old["value"].split()[-1]
    parts = _SELF_CORRECTION.split(value, maxsplit=1)
    # In a spoken self-correction both fragments must answer the delivered
    # question. A different project, a retraction or an alternative stays open.
    for part in parts:
        if (not re.fullmatch(r"(?:[\w-]+ ){0,3}" + re.escape(head), part, re.I)
                or re.search(r"\b(?:i|you|he|she|they|my|your|not|no|more|some|another|"
                             r"about|like|love|need|buy|bought|found|saw|want|have|got)\b",
                             part, re.I)):
            return ""
    replacement = parts[-1]
    return replacement[0].lower() + replacement[1:]


def tentative_reply_guidance(body: str, previous: str) -> str:
    """Keep uncertainty audible on an immediate answer to a single detail check."""
    question = _QUESTION.fullmatch(previous.strip())
    if not question or len(body) > 250:
        return ""
    final = _SELF_CORRECTION.split(body.strip().replace("’", "'"))[-1]
    without_doubt = _DOUBT.sub("", final)
    candidate, hedged = _HEDGE.subn("", without_doubt)
    if not hedged and without_doubt == final:
        return ""
    candidate = candidate.strip().rstrip(".!?")
    head = question["value"].split()[-1]
    # A short material can omit the noun from the question. This is only
    # conversational guidance. Settlement still requires its own evidence.
    if not (_answer_value(question, candidate, "", True)
            or re.fullmatch(r"[\w-]+(?: [\w-]+){0,2}", candidate)
            and _answer_value(question, f"{candidate} {head}", "", True)):
        return ""
    return (f"Their last suggestion, '{candidate}', is only a possibility. Earlier guesses "
            "are still unconfirmed. Respond in one short, conversational sentence. Express "
            "the possibility directly with 'might', 'could be', or the person's own 'maybe'. "
            "Leave it there. Omit material properties, advice and follow-up questions.")


def settle(host, cue, user_message_id):
    store, db = host._memory_store, host._chat_db
    row = store.get(cue.payload["memory_id"])
    if not current(row, store, timephrase.utcnow(), host._user_id):
        return False
    ask = (row.metadata or {}).get("memory_repair_ask", {})
    if ask.get("cue_id") != cue.id or claim_revision(row) != cue.payload.get("asked_revision"):
        return False
    answer = db.get_message_row(user_message_id) if user_message_id else None
    if not answer or answer.role != "user" or answer.session_id != ask["session_id"]:
        return False
    previous = db.get_messages_before(answer.session_id, before_id=answer.id, limit=1)
    if (not previous or previous[0].id != ask["message_id"] or previous[0].role != "assistant"
            or asked_question(cue.payload, previous[0].content) != ask["question"]):
        return False
    delivery = question_delivery(host, ask["message_id"], ask["question"])
    delivered = not ask["competing"] and delivery.get("question_delivery") in QUESTION_RECEIPTS
    old = _DETAIL.fullmatch(row.content)
    value = _answer_value(old, answer.content, ask["question"], delivered) if old else ""
    if not value:
        return False
    content = row.content[:old.start("value")] + value + row.content[old.end("value"):]
    receipt = {"version": 1, "target_id": row.id, "prior_revision": cue.payload["repair_revision"],
               "sources": [source_receipt(previous[0], ask["question"]),
                           source_receipt(answer, answer.content)]}
    embedding = host._embedder.embed(content) if content != row.content else None
    if content != row.content and embedding is None:
        return False
    return store.update(row.id, expected_claim_revision=cue.payload["asked_revision"],
                        content=content, embedding=embedding, confidence=max(row.confidence, .8),
                        metadata={"memory_repair": receipt}, metadata_merge=True,
                        provenance="stated") is not None
