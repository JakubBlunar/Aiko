from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.typed_groups import groups_for
from scripts.experience_group_replay import receipt


@pytest.fixture
def history(tmp_path):
    path = tmp_path / "experiences.db"
    db = ChatDatabase(path)
    embedder = SimpleNamespace(embed=lambda _: np.array([1., 0.], dtype=np.float32))
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        def add(*args):
            return receipt(db, store, embedder, *args)

        def lookup(row):
            return groups_for(row.id, db=db, store=store, owner="fiction")

        yield db, store, add, lookup


def test_overlapping_reports_across_sessions(history):
    db, store, add, lookup = history
    wish = add("assistant", "I'd love a reading lamp.", "fiction:early")
    event = add("user", "I installed the reading lamp for you.")
    response = add("assistant", "I tried the reading lamp you installed.")
    changes = store._get_conn().total_changes
    view = lookup(event)
    assert not view.partial
    group, = view.groups
    assert group.kind == "shared_experience"
    assert group.root.subject == "user"
    assert [(m.role, m.subject, m.memory_id) for m in group.updates] == [
        ("wish", "aiko", wish.id), ("response", "aiko", response.id)]
    for row in (wish, response):
        direct, = lookup(row).groups
        assert direct.root == group.root and len(direct.updates) == 1
        assert direct.updates[0].reported_at
    assert store._get_conn().total_changes == changes
    assert all(r.use_count == 0 for r in (wish, event, response))


@pytest.mark.parametrize("reason", [
    "owner", "actor", "object", "verb", "wish", "ambiguous", "expired", "withdrawn", "edit",
    "hypothetical", "negation", "no_address",
])
def test_no_shared_story_from_similarity(history, reason):
    db, store, add, lookup = history
    text = "I made the copper bookmark for you."
    if reason == "no_address":
        add("assistant", "I want a copper bookmark.")
        text = "I made the copper bookmark."
    first = add("user", text)
    if reason == "no_address":
        assert not lookup(first).groups
        return
    if reason == "ambiguous":
        add("user", text)
    second = add("user" if reason == "actor" else "assistant", {
        "object": "I love the brass bookmark you made.",
        "verb": "I love the copper bookmark you bought.",
        "wish": "I want a copper bookmark.",
        "hypothetical": "I might like the copper bookmark you made.",
        "negation": "I never tried the copper bookmark you made.",
    }.get(reason, "I love the copper bookmark you made."),
        "other:room" if reason == "owner" else "fiction:room")
    if reason == "expired":
        store.update(first.id, relevance_until="2000-01-01T00:00:00Z")
    if reason == "withdrawn":
        store.update(first.id, metadata={"superseded_by": second.id}, metadata_merge=True)
    if reason == "edit":
        with db._get_conn() as conn:
            conn.execute("UPDATE messages SET content='Revised' WHERE id=?",
                         (second.source_message_id,))
    assert not lookup(first).groups
    assert not lookup(second).groups


def test_extractor_does_not_splice_speakers_or_invent_delivery():
    from app.core.memory.experience_groups import reported_parts

    lines = [SimpleNamespace(id=1, role="user", content="I painted the lake mural for you."),
             SimpleNamespace(id=2, role="assistant",
                             content="I like the forest mural you painted.")]

    def draft(index, kind):
        row = lines[index]
        return dict(content="Aiko received the lake mural.", kind=kind, basis="reported",
                    destination="memory", evidence=[dict(message_id=row.id, quote=row.content)])

    drafts = [draft(0, "event"), draft(0, "fact"), draft(1, "self")]
    event, response = reported_parts(drafts, lines, "Mira")
    assert lines[0].content in event["content"] and "received" not in event["content"]
    assert response["content"] == lines[1].content
    assert response["temporal_type"] == "past_event"


@pytest.mark.parametrize(("speaker", "line", "role"), [
    ("user", "I built the garden arch because I wanted a shady seat.", "reason"),
    ("user", "I built the garden arch so that we could sit there.", "reason"),
    ("user", "The garden arch mattered to me because my sister designed it.", "meaning"),
    ("assistant", "I built the garden arch because I wanted a shady seat.", None),
    ("assistant", "You built the garden arch because you wanted shade.", None),
    ("user", "I painted the garden arch because I wanted a shady seat.", None),
    ("user", "I built the garden arch because maybe I wanted shade.", None),
    ("user", "The garden gate matters to me because it reminds me of home.", None),
    ("user", "I wanted a shady seat.", None),
    ("user", "Was the garden arch special because we painted it?", None),
])
def test_one_event_two_meanings(history, speaker, line, role):
    db, store, add, lookup = history
    action = add("user", "I built the garden arch.", "fiction:early")
    reaction = add("assistant", "I love the garden arch you built.")
    detail = add(speaker, line)
    groups = {g.kind: g for g in lookup(action).groups}
    assert groups["shared_experience"].updates[0].memory_id == reaction.id
    assert len(groups) == (2 if role else 1)
    if not role:
        assert not lookup(detail).groups
        return
    group = groups["personal_significance"]
    assert group.root == groups["shared_experience"].root
    assert group.updates[0].role == role
    assert lookup(detail).groups == (group,)
    with db._get_conn() as conn:
        conn.execute("DELETE FROM messages WHERE id=?", (detail.source_message_id,))
    assert [g.kind for g in lookup(action).groups] == ["shared_experience"]


def test_aikos_own_reason_cannot_resolve_ambiguous_events(history):
    _, _, add, lookup = history
    event = add("assistant", "I kept the paper ticket.")
    detail = add("assistant", "I kept the paper ticket because I liked the drawing.")
    group, = lookup(event).groups
    assert group.updates[0].subject == "aiko"
    add("assistant", "I kept the paper ticket.", "fiction:later")
    # Later reports cannot be the original action.
    assert lookup(detail).groups == (group,)
