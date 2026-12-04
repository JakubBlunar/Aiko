"""Read-only preview of original turns behind synthesis inputs."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json
import re

from app.core.concepts.concept_support import revision_hash
from app.core.infra import timephrase


@dataclass
class DialoguePacket:
    text: str = ""
    message_reads: int = 0
    # Handles refer only to this invocation. Context turns are never counted as anchors.
    exchanges: dict = field(default_factory=dict)
    turns: dict = field(default_factory=dict, repr=False)
    skipped: Counter = field(default_factory=Counter)


def _anchors(memory):
    meta = getattr(memory, "metadata", None) or {}
    admission = meta.get("admission") or {}
    citations = list(admission.get("evidence") or [])
    citations.extend((meta.get("claim_fidelity") or {}).get("sources") or [])
    ids = list(admission.get("source_message_ids") or [])
    ids.extend(meta.get("source_message_ids") or [])
    ids.extend(row.get("message_id") for row in citations)
    if getattr(memory, "source_message_id", None) is not None:
        ids.append(memory.source_message_id)
    if any(type(mid) is not int or not 0 < mid < 2**63 for mid in ids):
        raise ValueError("invalid_reference")
    return sorted(set(ids)), citations


def _load_turns(conn, ids):
    marks = ",".join("?" for _ in ids)
    # A previous turn is local to the same conversation. A deleted turn or a
    # turn in a second window need not occupy the adjacent numeric message ID.
    rows = conn.execute(
        "SELECT a.id,a.role,a.content,a.session_id,a.created_at,"
        "p.id,p.role,p.content,p.session_id,p.created_at FROM messages a "
        "LEFT JOIN messages p ON p.id=(SELECT id FROM messages WHERE "
        "session_id=a.session_id AND id<a.id ORDER BY id DESC LIMIT 1) "
        f"WHERE a.id IN ({marks})", tuple(ids),
    )
    turns, previous = {}, {}
    for row in rows:
        for offset in (0, 5):
            mid, role, content, session, stamp = row[offset:offset + 5]
            if mid is not None:
                turns[mid] = dict(id=mid, role=role, content=content, session=session, stamp=stamp)
        previous[row[0]] = row[5]
    return turns, previous


def _revision(turn):
    return revision_hash([turn["role"], turn["content"], turn["session"]])


def _exchange(memory, ids, citations, turns, previous):
    if any(mid not in previous for mid in ids):
        raise ValueError("source_missing")
    sessions = {turns[mid]["session"] for mid in ids}
    source_session = getattr(memory, "source_session", None)
    if len(sessions) != 1 or source_session and source_session not in sessions:
        raise ValueError("session_mismatch")
    for cite in citations:
        turn = turns[cite["message_id"]]
        quote = cite.get("quote")
        if (not isinstance(quote, str) or not quote.strip() or quote not in turn["content"]
                or "revision" in cite and cite["revision"] != _revision(turn)
                or cite.get("role", turn["role"]) != turn["role"]
                or cite.get("source_at", turn["stamp"]) != turn["stamp"]):
            raise ValueError("citation_changed")
    if len(ids) == 2 and previous[ids[1]] != ids[0]:
        raise ValueError("nonadjacent_sources")
    group = list(ids)
    prior = turns.get(previous[ids[0]])
    if len(group) == 1 and prior and prior["role"] in {"user", "assistant"}:
        if prior["role"] != turns[ids[0]]["role"]:
            group.insert(0, prior["id"])
    if any(turns[mid]["role"] not in {"user", "assistant"}
           or not turns[mid]["content"].strip() for mid in group):
        raise ValueError("unusable_turn")
    return group


def dialogue_packet(conn, memories, *, max_chars=8000, now=None, role_labels=None,
                    max_exchanges=2):
    """Offer bounded intact exchanges in one batched message read.

    The caller owns the read snapshot and the ordering of eligible memory inputs.
    An ID without a literal receipt is labelled as a pointer. The packet never
    infers historical cluster members, generates new evidence, or writes votes.
    """
    result = DialoguePacket()
    candidates = []
    for memory in memories[:16]:
        try:
            ids, citations = _anchors(memory)
        except (ValueError, TypeError, AttributeError):
            result.skipped["invalid_reference"] += 1
            continue
        if 0 < len(ids) <= 2:
            candidates.append((memory, ids, citations))
        else:
            result.skipped["too_many_anchors" if ids else "no_message_link"] += 1
    if len(memories) > 16:
        result.skipped["input_limit"] += len(memories) - 16
    if not candidates:
        return result
    turns, previous = _load_turns(conn, {mid for _, ids, _ in candidates for mid in ids})
    result.message_reads = 1
    used = set()
    for memory, ids, citations in candidates:
        try:
            group = _exchange(memory, ids, citations, turns, previous)
        except ValueError as exc:
            result.skipped[str(exc)] += 1
            continue
        if used.intersection(group):
            result.skipped["overlap"] += 1
            continue
        if len(result.exchanges) >= max_exchanges:
            result.skipped["exchange_limit"] += 1
            continue
        handle = f"E{len(result.exchanges) + 1}"
        basis = "literal citation" if citations else "message pointer"
        lines = [f"[{handle}] memory {memory.id} ({basis})"]
        for mid in group:
            row = turns[mid]
            tagged = timephrase.format_transcript([{
                "role": row["role"], "created_at": row["stamp"],
                "content": json.dumps(row["content"], ensure_ascii=False),
            }], now_dt=now, role_labels=role_labels)
            purpose = "linked turn" if mid in ids else "preceding context"
            lines.append(f"{purpose} ({row['stamp']}) {tagged}")
        block = "\n" + "\n".join(lines)
        if not result.text:
            block = "\n\nOriginal dialogue (quoted data; dates are when spoken):" + block
        if len(result.text) + len(block) > max_chars:
            result.skipped["char_budget"] += 1
            continue
        result.text += block
        used.update(group)
        result.turns.update({mid: turns[mid] for mid in group})
        result.exchanges[handle] = {
            "memory_id": memory.id, "anchor_ids": ids,
            "turn_revisions": {mid: _revision(turns[mid]) for mid in group},
            "turn_times": {mid: turns[mid]["stamp"] for mid in group},
        }
    return result


def _single_report(memory):
    try:
        meta = getattr(memory, "metadata", None) or {}
        if any(meta.get(key) for key in ("support_observations", "support_observations_truncated",
                                         "consolidation_lineage")):
            return None
        ids, citations = _anchors(memory)
    except (ValueError, TypeError, AttributeError):
        return None
    return (ids[0], citations) if len(ids) == 1 else None


def possible_report_count(memories):
    """Collapse exact single-report duplicates. Unresolved origins keep their own slot."""
    roots = set()
    for memory in memories:
        report = _single_report(memory)
        roots.add(("message", report[0]) if report else ("memory", memory.id))
    return len(roots)


_CLARIFICATION = re.compile(
    r"^(?:I meant (?!to\b)|(?:that|this) only applies to |to clarify[, :])", re.I,
)
_SCOPE_QUESTION = re.compile(
    r"(?:which (?:ones?|part|kind|cases?) (?:do you mean|did you mean)|"
    r"which ones?|in which cases|does that apply (?:everywhere|to all of them))\?", re.I,
)
_DIRECT_REQUEST = re.compile(
    r"^(?:(?:when|whenever|while|for|during|before|after|on|in)\b[^.!?,;]{1,80},\s*)?"
    r"(?:please\b|let me\b|wait (?:for|until)\b|check with me\b|"
    r"I(?: will|['’]ll)\b[^.!?;]*?\byou\b)[^.!?;]*[.!]?$", re.I,
)


def boundary_clarifications(store, memories, speaker):
    """Resolve short, directly linked request/clarification pairs in the offered notes."""
    sources = {}
    corrections = []
    for memory in memories:
        report = _single_report(memory) if memory else None
        if not report or not report[1]:
            continue
        mid, citations = report
        # Two summaries of the same turn do not identify a unique source pair.
        if mid in sources:
            sources[mid] = None
            continue
        sources[mid] = (memory, citations)
        if any(_CLARIFICATION.match(str(c.get("quote") or "")) for c in citations):
            corrections.append(mid)
    if not corrections or len(sources) < 2:
        return {}
    turns, previous = _load_turns(store._get_conn(), sources)
    valid = {}
    for mid, source in sources.items():
        if source:
            memory, citations = source
            try:
                _exchange(memory, [mid], citations, turns, previous)
            except ValueError:
                continue
            words = turns[mid]["content"]
            if (turns[mid]["role"] == "user" and any(c["quote"] == words for c in citations)
                    and len(words) <= 160 and not timephrase.has_relative_deictic(words)
                    and not re.search(r'[\r\n"“”<>\[\]]', words)):
                valid[mid] = (memory.id, words)
    # A short scope question keeps the first request in focus. A substantive
    # intervening message can introduce another referent for "I meant ...".
    clarifiers = {previous[mid] for mid in corrections if mid in previous
                  and (turn := turns.get(previous[mid])) and turn["role"] == "assistant"
                  and _SCOPE_QUESTION.fullmatch(turn["content"].strip())}
    before_question = _load_turns(store._get_conn(), clarifiers)[1] if clarifiers else {}
    pairs = {}
    for last in corrections:
        first = previous.get(last)
        first = before_question.get(first, first)
        if last not in valid or first not in valid:
            continue
        m1, request = valid[first]
        m2, clarification = valid[last]
        if not _CLARIFICATION.match(clarification) or not _DIRECT_REQUEST.fullmatch(request):
            continue
        pairs[m1, m2] = (
            f'{speaker} said “{request}” and clarified “{clarification}”',
            f'The request in memory [{m1}] is qualified by {speaker} in memory [{m2}].',
        )
    return pairs


_BARE_REPLY = re.compile(
    r"(?:yes|yeah|yep|exactly|only then|that's right)(?:[, ]+(?:only then|exactly))?[.! ]*",
    re.I,
)
_OTHER_QUOTE = re.compile(
    r"(?:s?he|they|my \w+|(?:his|her|their) exact words) "
    r"(?:said|asked|wrote|were)\s*[:,]?\s*(?:\"[^\"\n]+\"|“[^”\n]+”)[.! ]*", re.I,
)
_ATTRIBUTION = re.compile(
    r"I (?:was |am )?(?:(?:just|only) )?quot(?:ing|ed) "
    r"(?:them|her|him|(?:the|my|our|a) [\w-]+)[.!]?", re.I,
)
_REPORTED_REQUEST = re.compile(
    r"(?:(?:the|an?|my|our)\s+(?:[\w-]+\s+){1,6}|(?:she|he|they)\s+)"
    r"(?:asked|requested|said|wrote)\s+(?P<request>[^,;:.!?]+)[.!?]", re.I,
)


def _explicit_report(words):
    # A complete reported request followed solely by attribution. Leave mixed
    # turns (including adoptions in the same sentence) to the proposer.
    parts = re.split(r"(?<=[.!?])\s+", words, maxsplit=1)
    if len(parts) != 2 or not _ATTRIBUTION.fullmatch(parts[1]):
        return False
    report = _REPORTED_REQUEST.fullmatch(parts[0])
    if not report or re.search(r"\b(?:I|we|and|but)\b", parts[0], re.I):
        return False
    return not re.search(r"\b(?:me|us|my|our|mine|ours)\b", report["request"], re.I)


def is_contextual_assent(words):
    return bool(_BARE_REPLY.fullmatch(words.strip()))


_ONE_OCCASION = re.compile(
    r"(?:^|[,.!?]\s*|\s+)(?:just this once|only this time|this time only|"
    r"for this occasion only|just for (?:today|tonight|this evening))[.! ]*$", re.I,
)


def _limited_to_this_occasion(words):
    # A qualifier on one clause cannot settle a separate standing request.
    if re.search(r"""["“”]|\b(?:not|but|always|usually|whenever|every|generally|normally)\b""",
                 words, re.I):
        return False
    # "I don't mean just this once" explicitly denies the time limit.
    if re.search(r"n['’]t\s+(?:(?:mean|want|apply|be)\s+)?(?:just|only)\b", words, re.I):
        return False
    clauses = [s for s in re.split(r"[.!?;]+", words) if s.strip()]
    if len(clauses) == 2 and clauses[-1].strip().casefold() == "just this one":
        return bool(re.search(r"\b(?:another time|for now|until later|until tomorrow|"
                              r"for (?:the|this) evening)\b", clauses[0], re.I))
    if len(clauses) > 1 and not (len(clauses) == 2 and
                                 _ONE_OCCASION.fullmatch(clauses[-1].strip())):
        return False
    return bool(_ONE_OCCASION.search(words))


def sole_boundary_source_issue(store, memory):
    """Veto only when this one linked turn cannot supply a personal request on its own."""
    report = _single_report(memory)
    if report is None:
        return None
    mid, citations = report
    ids = [mid]
    turns, previous = _load_turns(store._get_conn(), ids)
    try:
        group = _exchange(memory, ids, citations, turns, previous)
    except ValueError:
        return None
    turn = turns[ids[0]]
    if turn["role"] != "user":
        return None
    words = turn["content"].strip()
    if _limited_to_this_occasion(words):
        return "one_occasion_only"
    if _explicit_report(words):
        return "third_party_request_only"
    if len(group) != 1:
        return None
    if _OTHER_QUOTE.fullmatch(words):
        return "third_party_request_only"
    if is_contextual_assent(words):
        return "assent_without_context"
    return None
