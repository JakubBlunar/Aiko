"""Keep a direct correction of who acted together with the event it qualifies."""
import re

from app.core.memory.participant_observation import (
    ATTACH_ACTION, attachment_action, attachment_words,
)
from app.core.infra import timephrase


def actor_contrast(words):
    change = re.fullmatch(rf"It was (me|you) who {ATTACH_ACTION} the [a-z-]+"
                          r"(?: [a-z-]+){0,3}, not (me|you)[.!]?", words, re.I)
    return bool(change and change[1].casefold() != change[2].casefold())


def _individual_report(note, speaker, rows, user_name):
    """Keep the original participant words when the other side is in a different batch."""
    words = speaker.content
    change = actor_contrast(words)
    if (timephrase.has_relative_deictic(words)
            or any(note.get(key) for key in ("observation", "event_time", "event_time_evidence"))
            or not (attachment_action(words) or change)):
        return note
    following = next((r for r in rows if r.id == speaker.id + 1 and r.role == "assistant"
                      and r.session_id == speaker.session_id), None)
    original = note
    refs = note.get("evidence")
    if not change and (not isinstance(refs, list) or len(refs) != 2):
        # A collector may point only to a literal read-back. The earlier
        # user line must independently contain the entire action.
        spans = attachment_action(words)
        if (not following or not _eligible(note, (following,)) or len(refs) != 1
                or "actor" not in spans or words[slice(*spans["actor"])] not in {"I", "You"}
                or following.content != attachment_words(words, "user", spans)):
            return note
        note = {**note, "evidence": [{"message_id": speaker.id, "quote": words}]}
    if following and isinstance(refs, list) and len(refs) == 2:
        # An assistant explanation may be a partial citation. Validate it
        # before discarding it. Require the complete user account itself.
        extra = [s for s in refs if isinstance(s, dict)
                 and type(s.get("message_id")) is int and s["message_id"] == following.id
                 and isinstance(s.get("quote"), str) and s["quote"].strip()
                 and s["quote"] in following.content]
        if len(extra) == 1:
            note = {**note, "evidence": [s for s in refs if s is not extra[0]]}
    if change and note.get("basis") in ("stated", "explicit correction"):
        note = {**note, "basis": "reported"}
    if not _eligible(note, (speaker,)) or len(note["evidence"]) != 1:
        return original
    return dict(content=f'{user_name} said, “{words}”', kind="event",
                temporal_type="past_event", basis="reported", destination="memory",
                salience=note.get("salience", .5),
                evidence=[{"message_id": speaker.id, "quote": words}])


def corrected_actor(clause, action, item):
    match = re.fullmatch(rf"it was (you|me) who {re.escape(action)} the {re.escape(item)}"
                         r"(?:, not (me|you))?", clause, re.I)
    if not match or match[1].casefold() == (match[2] or "").casefold():
        return ""
    return "You" if match[1].casefold() == "you" else "I"


def _changes_actor(first, last):
    roles = attachment_action(first)
    if not roles or "actor" not in roles:
        return False

    def value(key):
        return first[slice(*roles[key])]

    actor = value("actor")
    if actor not in {"I", "You"}:
        return False
    revised = corrected_actor(last.rstrip(".!"), value("action"), value("item"))
    return bool(revised and revised != actor)


def _eligible(candidate, pair):
    if (candidate.get("kind") not in {"event", "fact"}
            or candidate.get("basis", "reported") != "reported"
            or candidate.get("destination", "memory") != "memory"
            or any(candidate.get(key) for key in ("follow_through", "contextual_relation",
                                                   "supersedes_memory_id", "item_context"))):
        return False
    evidence = candidate.get("evidence")
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= 2:
        return False
    for citation in evidence:
        if not isinstance(citation, dict) or type(citation.get("message_id")) is not int:
            return False
        quote = citation.get("quote")
        if not isinstance(quote, str) or not quote.strip() or not any(
                row.id == citation["message_id"] and row.content == quote for row in pair):
            return False
    return True


def correction_sources(memory, store, text):
    """Expose both complete, visible quotes to the existing verified account reader."""
    from app.core.memory.observation_receipts import receipt_sources_current

    meta = memory.metadata or {}
    fidelity = meta.get("claim_fidelity") or {}
    sources = fidelity.get("sources")
    if (meta.get("content_versions") or memory.kind != "event" or text != memory.content
            or not isinstance(sources, list) or len(sources) != 2 or not all(
                isinstance(s, dict) and s.get("session_id") == memory.source_session
                and s.get("role") == "user" and isinstance(s.get("quote"), str)
                and f'“{s["quote"]}”' in text for s in sources)):
        return ()
    if (not _changes_actor(*(s["quote"] for s in sources))
            or not receipt_sources_current(fidelity, store)):
        return ()
    return tuple((s["message_id"], s["session_id"], s["quote"]) for s in sources)


def prepare_actor_changes(candidates, rows, session_key, user_name, *, recover=False):
    """Only join complete, adjacent testimony already in this collector window.

    A proposal for either side earns one chance at normal admission with both
    citations. Recover one omitted, explicitly contrasted correction at the
    end of a completed collection pass. Never override a different use of it.
    """
    speakers = [r for r in rows if r.session_id == session_key and r.role == "user"]
    if len(speakers) == 1:
        speaker = speakers[0]
        if (recover and actor_contrast(speaker.content)
                and not timephrase.has_relative_deictic(speaker.content) and not any(
                    s.get("message_id") == speaker.id for note in candidates
                    for s in note.get("evidence") or [] if isinstance(s, dict))):
            # A complete pass may cite only the assistant's reply, missing
            # a direct correction. Give the correction its own admission.
            candidates = [*candidates, dict(kind="event", evidence=[
                {"message_id": speaker.id, "quote": speaker.content}])]
        return [_individual_report(note, speaker, rows, user_name) for note in candidates]
    if len(speakers) < 2:
        return candidates
    result = list(candidates)
    recovered = False
    for first, last in zip(speakers, speakers[1:], strict=False):
        if (first.id >= last.id or not last.content.casefold().startswith("it was ")
                or not _changes_actor(first.content, last.content)):
            continue
        pair = first, last
        selected = [i for i, cand in enumerate(result) if _eligible(cand, pair)]
        if not selected and (
            not recover or recovered or ", not " not in last.content.casefold()
            or any(src.get("message_id") in (first.id, last.id) for cand in result
                   for src in (cand.get("evidence") or []) if isinstance(src, dict))
        ):
            continue
        report = {
            "content": (f'{user_name} first said, “{first.content}” '
                        f'Then {user_name} corrected the account, “{last.content}”'),
            "kind": "event", "temporal_type": "past_event", "event_time": None,
            "basis": "reported", "destination": "memory",
            "salience": result[selected[0]].get("salience", .5) if selected else .5,
            "evidence": [{"message_id": r.id, "quote": r.content} for r in pair],
        }
        if not selected:
            result.append(report)
            recovered = True
            continue
        result[selected[0]] = report
        for i in reversed(selected[1:]):
            result.pop(i)
    return result
