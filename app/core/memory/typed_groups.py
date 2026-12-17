"""One-hop, owner-scoped views over explicit memory links. No new evidence votes."""
from dataclasses import dataclass
import sqlite3

from app.core.conversation.topic_memory_policy import topic_member_eligible
from app.core.memory.memory_origin import memory_origin
from app.core.memory.memory_relations import reference_revision
from app.core.memory.plan_reports import STATUSES
from app.core.memory.plan_timing import historical_plan
from app.core.memory.recall_records import source_ids, source_state


@dataclass(frozen=True)
class GroupKind:
    name: str
    field: str
    anchor_role: str
    roles: frozenset[str]


# A correction and a different situation can both refer to the same observation.
# Only the first puts the original claim in question.
KINDS = (
    GroupKind("plan", "follow_through", "intention", frozenset(STATUSES)),
    GroupKind("revision", "contextual_relation", "original",
              frozenset({"correction", "changed_preference"})),
    GroupKind("contrast", "contextual_relation", "example",
              frozenset({"different_context", "counterexample"})),
)


@dataclass(frozen=True)
class Member:
    memory_id: int
    role: str
    revision: str
    message_id: int
    subject: str = ""
    reported_at: str = ""


@dataclass(frozen=True)
class Group:
    kind: str
    root: Member
    updates: tuple[Member, ...]


@dataclass(frozen=True)
class View:
    groups: tuple[Group, ...] = ()
    partial: bool = False


# Keep the literal JSON paths identical to the existing SQLite expression
# indexes. The partial indexes require the json_valid predicate.
_INCOMING = {
    field: ("SELECT id FROM memories WHERE json_valid(metadata) AND "
            f"json_extract(metadata, '$.{field}.prior_memory_id') = ? "
            "ORDER BY id DESC LIMIT ?")
    for field in ("follow_through", "contextual_relation")
}


def _visible(row, store, db, owner):
    if not topic_member_eligible(row) or historical_plan(row):
        return False
    session = row.source_session
    if not isinstance(session, str) or not session.startswith(owner + ":"):
        return False
    origin = memory_origin(row)
    if (origin.domain != "conversation" or origin.subject not in {"user", "aiko"}
            or origin.mode not in {"intention", "observation", "declaration"}):
        return False
    meta = row.metadata or {}
    sources = (meta.get("claim_fidelity") or {}).get("sources")
    role = "assistant" if origin.subject == "aiko" else "user"
    if (meta.get("content_versions") or meta.get("promise_status") == "dropped"
            or not sources or not any(source.get("message_id") == row.source_message_id
                                      for source in sources)
            or any(s.get("session_id") != session or s.get("role") != role for s in sources)):
        return False
    return source_state(row, store, db, owner) == "receipts_present"


def _edge(root, update, field):
    # source_state already checks the target revision, current citations,
    # receipt shape and validity of any earlier reports in the chain.
    link = (update.metadata or {}).get(field)
    if not isinstance(link, dict) or link.get("prior_memory_id") != root.id:
        return None
    report = link.get("report")
    subject = memory_origin(root).subject
    role = link.get("status" if field == "follow_through" else "relation")
    kind = next((k for k in KINDS if k.field == field and role in k.roles), None)
    if (not kind or not isinstance(report, dict) or link.get("sources") != [report]
            or link.get("subject") != subject or memory_origin(update).subject != subject
            or report.get("role") != ("assistant" if subject == "aiko" else "user")
            or report.get("session_id") != update.source_session
            or not any(s.get("message_id") == report.get("message_id")
                       and s.get("quote") == report.get("quote")
                       for s in update.metadata["claim_fidelity"]["sources"])
            or report["message_id"] <= max(source_ids(root), default=0)):
        return None
    return kind, Member(update.id, role, reference_revision(update), report["message_id"])


def groups_for(anchor_id, *, store, db, owner):
    """Return only directly witnessed memberships. Never walk through another anchor."""
    if type(anchor_id) is not int or not isinstance(owner, str) or not owner or ":" in owner:
        return View(partial=True)
    try:
        anchor = store.get(anchor_id)
        if not _visible(anchor, store, db, owner):
            return View(partial=True)
        pairs = []
        partial = False
        for field in _INCOMING:
            link = (anchor.metadata or {}).get(field)
            if link:
                pairs.append((link["prior_memory_id"], anchor_id, field))
        for field, query in _INCOMING.items():
            room = 8 - len(pairs)
            rows = store._get_conn().execute(query, (anchor_id, room + 1)).fetchall()
            partial |= len(rows) > room
            pairs.extend((anchor_id, mid, field) for mid, in rows[:room])

        collected = {}
        for prior, later, field in pairs:
            neighbor = store.get(prior if later == anchor_id else later)
            if not _visible(neighbor, store, db, owner):
                partial = True
                continue
            root, update = (neighbor, anchor) if later == anchor_id else (anchor, neighbor)
            edge = _edge(root, update, field)
            if not edge:
                partial = True
                continue
            kind, member = edge
            original = Member(root.id, kind.anchor_role, reference_revision(root),
                              root.source_message_id)
            key = (kind.name, original)
            if key not in collected and len(collected) >= 2:
                partial = True
                continue
            updates = collected.setdefault(key, [])
            if member not in updates:
                updates.append(member)
        from app.core.memory.experience_groups import experiences

        explicit = tuple(Group(kind, root, tuple(sorted(items, key=lambda m: m.message_id)))
                         for (kind, root), items in collected.items())
        extra = experiences(anchor, store=store, db=db, owner=owner, visible=_visible)
        combined = explicit + extra.groups
        return View(combined[:2], partial or extra.partial or len(combined) > 2)
    except (AttributeError, KeyError, TypeError, ValueError, sqlite3.Error):
        return View(partial=True)
