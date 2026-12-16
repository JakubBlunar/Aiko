"""Keep a direct correction of who acted together with the event it qualifies."""
import re

from app.core.memory.participant_observation import attachment_action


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
