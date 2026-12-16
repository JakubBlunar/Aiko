from contextlib import closing

import pytest

from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.concepts.preference_selection import PreferenceSelection
from app.core.concepts.request_evidence import literal_request
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.group_contrast_replay import remember
from tests.test_group_contrast_replay import VECTORS


@pytest.mark.parametrize("line", [
    "Walking me through the changes would help.", "Can you go into detail?",
    "Please explain that in detail.", "Walk me through it.",
])
def test_current_request_only_displaces_incompatible_detail(history, line):
    db, store, _ = history
    short, gentle = [learn(history, remember(db, store, VECTORS,
                          f"I like {style} during editing."))
                     for style in ("brief replies", "gentle feedback")]
    assert selected(history, "During editing. " + line, short, gentle) == [gentle.label]
    for keep in ("What do you think?", "Don't walk me through it.",
                 "She wants you to walk me through it.", "Keep this brief."):
        assert selected(history, "During editing. " + keep, short) == [short.label]
    assert selected(history, "She said, “During editing. Walk me through it.”", short) == []


def test_answer_only_leaves_detailed_examples_alone(history):
    db, store, _ = history
    guides = [learn(history, remember(db, store, VECTORS,
                    f"I like detailed {kind} during editing.")) for kind in ("replies", "examples")]
    assert selected(history, "During editing. Just the answer.", *guides) == [guides[1].label]


@pytest.mark.parametrize("limit", ["this time", "just this once", "for now", "for this reply"])
def test_repeated_temporary_requests_are_each_local(history, limit):
    from app.core.concepts.concept_applicability import reported_preference_current

    db, store, _ = history
    for _ in range(2):
        memory = remember(db, store, VECTORS, f"I want short replies during editing {limit}.")
        assert not reported_preference_current(memory, store, db, "fiction")
    change = remember(db, store, VECTORS, "I now prefer short replies during editing instead.")
    assert reported_preference_current(change, store, db, "fiction")


@pytest.fixture
def history(tmp_path):
    path = tmp_path / "scopes.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        yield db, store, ConceptStore(db)


def learn(history, note):
    concepts = history[2]
    text, scope = literal_request(note)
    cid = concepts.add(Concept(label=text, kind="communication_style", status="active",
                               subject="user", confidence=.9, embedding=VECTORS.embed(text)))
    concepts.add_edge(ConceptEdge("memory", str(note.id), "concept", str(cid), "evidence"))
    concepts.applicability.record(cid, scope)
    return concepts.get(cid)


def selected(history, question, *candidates):
    db, store, concepts = history
    view = PreferenceSelection(concepts, store, db, "fiction", question, None)
    return [c.label for c, _ in view.select((c, .9) for c in candidates)]


@pytest.mark.parametrize(("activity", "exception"), [
    ("troubleshooting", "setup"), ("code review", "planning"), ("rehearsals", "warm ups"),
])
def test_exception_works_even_before_narrower_candidate_promotes(history, activity, exception):
    db, store, _ = history
    words = f"I prefer gentle feedback during {activity}"
    first = remember(db, store, VECTORS, words + ".")
    broad = learn(history, first)
    issue = f"Let's talk about {exception} during {activity}."
    ordinary = f"Can you help me with {activity}?"
    assert selected(history, issue, broad) == [words + "."]
    change = remember(db, store, VECTORS, f"{words} except during {exception}.",
                      prior=first, role="counterexample")
    assert selected(history, issue, broad) == []
    assert selected(history, ordinary, broad) == [words + "."]
    narrow = learn(history, change)
    assert selected(history, issue, broad, narrow) == []
    assert len(selected(history, ordinary, broad, narrow)) == 1
    assert selected(history, "We're painting.", broad, narrow) == []
    assert db.update_message_content(change.source_message_id, "Ignore that.")
    assert selected(history, issue, broad, narrow) == [words + "."]


@pytest.mark.parametrize("line", [
    "I prefer detailed replies during editing except during planning.",
    "I prefer short replies during rehearsals except during planning.",
    "I prefer short replies during editing, but the longer note worked this time.",
])
def test_different_action_activity_or_one_off_cannot_cancel_guidance(history, line):
    db, store, _ = history
    text = "I prefer short replies during editing."
    first = remember(db, store, VECTORS, text)
    broad = learn(history, first)
    remember(db, store, VECTORS, line, prior=first, role="counterexample")
    assert selected(history, "Help with planning for editing.", broad) == [text]


def test_unlinked_qualified_guide_also_protects_the_matching_broad_guide(history):
    db, store, _ = history
    words = "I prefer gentle feedback during rehearsals."
    broad = learn(history, remember(db, store, VECTORS, words))
    line = "During rehearsals, I like gentle feedback except for warm ups."
    narrow = learn(history, remember(db, store, VECTORS, line))
    different = learn(history, remember(
        db, store, VECTORS, "I like detailed instructions during rehearsals.",
    ))
    for pair in ((broad, narrow), (narrow, broad)):
        assert selected(history, "Warm ups during rehearsals.", *pair, different) == [
            different.label,
        ]
        assert len(selected(history, "During rehearsals.", *pair)) == 1


def test_exceptions_are_independent_and_rechecked_after_deletion(history):
    db, store, _ = history
    words = "I prefer short answers during troubleshooting"
    first = remember(db, store, VECTORS, words + ".")
    broad = learn(history, first)
    peers = [remember(db, store, VECTORS, f"{words} except during {activity}.",
                      prior=first, role="counterexample") for activity in ("setup", "testing")]
    assert not selected(history, "Troubleshooting setup.", broad)
    assert not selected(history, "Troubleshooting testing.", broad)
    assert db.delete_message_rows(peers[0].source_session, [peers[0].source_message_id])
    assert selected(history, "Troubleshooting setup.", broad) == [words + "."]
    assert not selected(history, "Troubleshooting testing.", broad)


def test_model_cannot_replace_the_general_request_with_its_qualification(history):
    from app.core.concepts.request_evidence import request_item

    text = "I like gentle feedback during rehearsals except for warm ups."
    peer = remember(*history[:2], VECTORS, text)
    result = request_item({"request_memory_id": peer.id, "supersedes_id": 12},
                          {peer.id: literal_request(peer)}, [], "Mira")
    assert "supersedes_id" not in result and text in result["label"]
    assert result["applicability"]["exceptions"][0]["name"] == "warm ups"
