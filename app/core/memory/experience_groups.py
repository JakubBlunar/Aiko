"""Read-only, local associations between separate first-person reports."""
from dataclasses import dataclass
import re

from app.core.memory.memory_origin import memory_origin
from app.core.memory.memory_relations import reference_revision

# Match the named object in order. Never use a bag of shared topic words.
_OBJECT = r"(?P<object>[\w-]+(?: [\w-]+){1,6})"
_VERB = (r"(?P<verb>made|built|bought|brought|installed|added|fixed|moved|painted|"
         r"gave|wrote|sent|shared|designed|chose|planted|recorded|played|read|watched)")
_WISH = re.compile(r"I(?: want| wish I had|['’]d love| would love) (?:a|an|the) " + _OBJECT)
_RESPONSE = re.compile(
    r"I (?:love|like|liked|tried|noticed|saw|used|enjoyed|kept|found) the " + _OBJECT
    + r" (?:that )?you " + _VERB + r"(?: for me)?")
_ACTION = re.compile(r"I " + _VERB + r" (?:a|an|the) " + _OBJECT)
_UNCLEAR = re.compile(
    r"\b(?:or|and|but|not|never|might|maybe|almost|if|unless|other|another|different|"
    r"except|only|instead|for|to|from|by|with|you|they|he|she|because|while|when)\b", re.I)
_RADIUS = 64


@dataclass(frozen=True)
class Part:
    role: str
    target: str
    verb: str
    addressed: bool = False


def _parse(text):
    if not isinstance(text, str) or len(text) > 240:
        return None
    line = text.removesuffix(".").removesuffix("!")
    addressed = line.endswith(" for you")
    for role, pattern in (("wish", _WISH), ("response", _RESPONSE), ("action", _ACTION)):
        match = pattern.fullmatch(line.removesuffix(" for you") if role == "action" else line)
        if match and not _UNCLEAR.search(match["object"]):
            return Part(role, match["object"].casefold(), match.groupdict().get("verb", ""),
                        addressed)
    return None


def _part(row):
    receipt = (row.metadata or {}).get("claim_fidelity") or {}
    sources = receipt.get("sources") or []
    if (receipt.get("basis") != "reported" or len(sources) != 1
            or not isinstance(sources[0], dict) or not row.source_message_id):
        return None
    part = _parse(sources[0].get("quote"))
    if part and (part.role == "wish" or row.temporal_type != "future_plan"):
        return part
    return None


def _shared(action, other, same, earlier):
    if same:
        return False
    if other.role == "wish":
        return not earlier and action.addressed
    return other.role == "response" and earlier and action.verb == other.verb


def experiences(anchor, *, store, db, owner, visible):
    """Match only direct witnesses in a fixed local window, including across sessions."""
    from app.core.memory.typed_groups import Group, Member, View

    focus = _part(anchor)
    if not focus:
        return View()
    # Check competing actions around each possible response as well, so
    # looking up from the action end cannot silently resolve ambiguity.
    radius = 2 * _RADIUS if focus.role == "action" else _RADIUS
    rows = store.get_many(range(max(1, anchor.id - radius), anchor.id + radius + 1))
    found = []
    for row in rows.values():
        if not (row.source_session or "").startswith(owner + ":"):
            continue
        part = _part(row)
        if not part or part.target != focus.target:
            continue
        if row.id != anchor.id and not visible(row, store, db, owner):
            continue
        msg = db.get_message_row(row.source_message_id)
        source = row.metadata["claim_fidelity"]["sources"][0]
        if (not msg or msg.content.strip() != source["quote"] or msg.role != source["role"]
                or msg.session_id != row.source_session):
            continue
        member = Member(row.id, part.role, reference_revision(row), msg.id,
                        memory_origin(row).subject, str(msg.created_at))
        found.append((member, part))
        if len(found) > 8:
            return View(partial=True)
    links = {}
    for other, detail in found:
        if detail.role == "action":
            continue
        possible = []
        for event, action in found:
            if (action.role != "action" or abs(event.memory_id - other.memory_id) > _RADIUS
                    or event.message_id == other.message_id):
                continue
            if _shared(action, detail, event.subject == other.subject,
                       event.message_id < other.message_id):
                possible.append(event)
        if len(possible) == 1 and anchor.id in (possible[0].memory_id, other.memory_id):
            links.setdefault(possible[0], []).append(other)
    return View(tuple(Group("shared_experience", event,
                            tuple(sorted(items, key=lambda m: m.message_id)))
                      for event, items in links.items()))


def experience_guide(rows):
    parts = [(row.role, part) for row in rows if (part := _parse(row.content.strip()))]
    if any(p.role == "action" and any(role != speaker and q.role in {"wish", "response"}
                                     for role, q in parts) for speaker, p in parts):
        return ("Consider each speaker's part separately. For a meaningful exchange, keep "
                "the action as an event and the other person's own response as a separate "
                "note. Quote each full message under its own ID. Aiko's entry needs kind=self "
                "and her exact first-person wording as content. One response can be a "
                "past_event. Don't infer a habit, a reason or a shared object.")
    return ""


def reported_parts(candidates, rows, user_name):
    """Keep the original actor, target and scope even if a draft merged two objects."""
    from app.core.infra import timephrase

    offered = {r.id: r for r in rows}
    seen = set()
    for note in candidates:
        evidence = note.get("evidence")
        if (note.get("kind") not in {"event", "self", "preference", "fact"}
                or note.get("basis") != "reported" or note.get("destination") != "memory"
                or not isinstance(evidence, list) or len(evidence) != 1
                or not isinstance(evidence[0], dict)
                or type(evidence[0].get("message_id")) is not int
                or any(note.get(key) is not None for key in (
                    "supersedes_memory_id", "contextual_relation", "follow_through",
                    "observation", "event_time", "event_time_evidence"))):
            yield note
            continue
        row = offered.get(evidence[0]["message_id"])
        if (not row or row.role != ("assistant" if note["kind"] == "self" else "user")
                or evidence[0].get("quote") != row.content
                or not (part := _parse(row.content)) or part.role == "wish"
                or (part.role == "action" and not part.addressed)
                or timephrase.has_relative_deictic(row.content)):
            yield note
            continue
        if row.id not in seen:
            seen.add(row.id)
            own = row.role == "assistant"
            words = row.content if own else f"{user_name} said, “{row.content}”"
            yield dict(note, content=words, kind="self" if own else "event",
                       temporal_type="past_event")
