"""An impression has a speaker. Its imagery is not a second personal history."""
from contextlib import closing
import json
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.conversation.digest_fidelity import parse_claims
from app.core.conversation.topic_digest_sources import capture_sources
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory, admit_source_note
from app.core.memory.memory_integrity import compatible_memories
from app.core.memory.memory_origin import claim_source_refusal, memory_origin
from app.core.memory.memory_store import MemoryStore
from scripts.personal_reading_replay import KEY, LINES, fixture


@pytest.mark.parametrize(("line", "crop", "unsupported", "mode"), [
    ("I imagine lanterns over a quiet harbour.", "lanterns over a quiet harbour",
     "I saw lanterns over a quiet harbour.", "hypothetical"),
    ("I'm picturing a silver train.", "a silver train", "I rode a silver train.", "hypothetical"),
    ("Like a tiny lightning bolt.", "a tiny lightning bolt",
     "I saw a tiny lightning bolt.", "hypothetical"),
    ("The clean lines remind me of railway tracks.", "railway tracks",
     "I walked on railway tracks.", "interpretation"),
    ("The long pauses strike me as wonderfully tense.", "long pauses",
     "I always enjoy long pauses.", "interpretation"),
])
@pytest.mark.parametrize("writer", ["inline", "extractor"])
def test_cropped_image_cannot_turn_into_an_experience(line, crop, unsupported, mode, writer):
    row = SimpleNamespace(session_id=KEY, id=1, content=line, role="assistant",
                          created_at=timephrase.utcnow().isoformat())
    candidate = dict(kind="self", content=unsupported, evidence=[dict(message_id=1, quote=crop)])
    assert not admit_memory(candidate, [row], session_key=KEY, writer=writer).accepted
    fixed, admission = admit_source_note(candidate, [row], session_key=KEY, writer=writer)
    assert admission.accepted and fixed["content"] == "I said: " + line
    assert admission.metadata["memory_origin"]["mode"] == mode
    if writer == "inline":
        del candidate["evidence"]
        assert not admit_memory(candidate, [row], session_key=KEY, writer=writer).accepted


def test_their_observation_does_not_inherit_the_reaction_or_become_a_habit():
    rows = [SimpleNamespace(session_id=KEY, id=i, role=role, content=line,
                            created_at=timephrase.utcnow().isoformat())
            for i, (role, line) in enumerate(zip(("user", "assistant"), LINES[0], strict=True), 1)]
    candidate = dict(kind="event", evidence=[dict(message_id=1, quote=LINES[0][0])])
    for content in ("Mira saw lanterns over a quiet harbour.", "Mira often notices amber windows."):
        proposal = dict(candidate, content=content)
        result = admit_memory(proposal, rows, session_key=KEY, writer="extractor")
        assert not result.accepted
        assert result.metadata["claim_fidelity_refusal"] == "imported_reading"
    candidate["content"] = "Mira saw two amber windows above the hedge."
    assert admit_memory(candidate, rows, session_key=KEY, writer="extractor").accepted


def test_a_separate_actual_preference_keeps_its_own_scope():
    line = "I love high contrast."
    row = SimpleNamespace(session_id=KEY, id=1, content="I picture a lighthouse. " + line,
                          role="assistant", created_at=timephrase.utcnow().isoformat())
    candidate = dict(kind="self", content=line, evidence=[dict(message_id=1, quote=line)])
    admission = admit_memory(candidate, [row], session_key=KEY, writer="extractor")
    assert admission.accepted and "personal_reading" not in admission.metadata


@pytest.fixture
def saved(tmp_path):
    path = tmp_path / "reading.db"
    db = ChatDatabase(path)
    vectors = iter(np.eye(len(LINES), dtype=np.float32))
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        fixture(db, store, SimpleNamespace(embed=lambda _: next(vectors)))
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        rows = sorted(store.list_recent(), key=lambda row: row.id)
        assert [m.content for m in rows] == [line for _, line in LINES]
        yield db, store, rows


def test_real_impression_is_recallable_without_a_false_episode(saved):
    _, store, rows = saved
    image, feeling, comparison, taste = rows
    assert [memory_origin(m).mode for m in rows] == [
        "hypothetical", "interpretation", "interpretation", "declaration"]
    assert not compatible_memories(feeling, taste)
    assert not compatible_memories(comparison, feeling, consolidation=True)
    assert not compatible_memories(image, comparison)
    sources = capture_sources(SimpleNamespace(
        member_ids=[m.id for m in rows], representative_id=feeling.id), store)
    assert image.id not in sources.ids and feeling.id in sources.ids

    def digest(subject, scope):
        claim = dict(text="Aiko heard long pauses at the concert.", subject=subject,
                     scope=scope, source_ids=[feeling.id])
        return parse_claims(json.dumps({"claims": [claim]}), [feeling], timephrase.utcnow())

    assert not digest("aiko", "history")
    assert not digest("relationship", "interpretation")
    assert not digest("user", "interpretation")
    assert not digest("aiko", "reported_pattern")
    result = digest("aiko", "interpretation")
    assert feeling.content in result["text"] and "concert" not in result["text"]


def test_meta_support_does_not_upgrade_imagery_into_a_taste(saved):
    db, _, rows = saved
    store = ConceptStore(db)

    def add(kind, label, sources):
        concept = Concept(label=label, subject="aiko", kind=kind, status="active",
                          evidence_model="set" if kind == "taste" else "meta", confidence=.9,
                          distinct_source_count=3, evidence_count=3,
                          embedding=np.ones(4, dtype=np.float32))
        store.add(concept)
        store.dependencies.add(concept.concept_id, [sources])
        return concept.concept_id

    for row in rows:
        reason = claim_source_refusal(row, subject="aiko", kind="taste")
        taste = add("taste", row.content, [("memory", str(row.id))])
        assert store.dependencies.assess(taste)["viable"] == (row is rows[-1])
        assert bool(reason) == (row is not rows[-1])
        higher = add("generalization", "A pattern in my taste " + str(taste),
                     [("concept", str(taste))])
        assert store.dependencies.assess(higher)["viable"] == (row is rows[-1])
