from types import SimpleNamespace

from app.core.memory.public_knowledge import browse, personal_recall, prompt_line, status


def row(mid, **metadata):
    return SimpleNamespace(id=mid, content="The gallery opens at nine except on Sundays.",
                           metadata=metadata, tier="long_term")


def test_old_claims_keep_identity_and_strength_when_browsed():
    records = [row(1), row(2, source_url="https://gallery.example/hours"),
               row(3, source_url="javascript:alert(1)")]
    store = SimpleNamespace(iter_by_kind=lambda kind: records if kind == "knowledge" else [])
    assert browse(store, "gallery", 0, 2)["total"] == 3
    assert browse(store, "gallery.example", 0, 2)["items"][0]["id"] == 2
    assert "URL only" in prompt_line(records[1])
    assert "untraced" in prompt_line(records[2])


def test_stale_and_disputed_rows_remain_inspectable():
    assert status(row(1, valid_until="2001-01-01")) == "expired"
    assert status(row(2, superseded_by=4)) == "superseded"
    assert status(row(3, flags={"conflict": True})) == "disputed"
    assert personal_recall("What did we decide about the gallery?")
    assert not personal_recall("When did the gallery open?")


def test_current_answer_wins_even_when_superseded_embedding_is_closer():
    import numpy as np
    from app.core.memory.knowledge_grounding import lookup_knowledge

    old = row(1, superseded_by=2)
    current = row(2)
    old.embedding = np.array([1., 0.])
    current.embedding = np.array([.9, .1])
    ranked, count = lookup_knowledge([old, current], old.embedding, threshold=.5, limit=1,
                                     question="When does the gallery open?")
    assert count == 1 and ranked[0][1].id == 2


def test_version_region_and_historical_qualification():
    from app.core.memory.public_knowledge import usable_for

    item = row(1, region="Japan", version="2.1")
    assert usable_for(item, "What shipped in Japan for version 2.1?")
    assert not usable_for(item, "What shipped in Canada for version 2.1?")
    assert not usable_for(item, "What shipped in Japan for version 2.10?")
    old = row(2, claim_scope="dated", as_of="2005-05-01")
    assert not usable_for(old, "What is the latest timetable?")
    assert usable_for(old, "Which timetable applied on 2005-05-01?")


def test_release_labels_apply_to_public_findings_and_never_just_number_substrings():
    from app.core.memory.public_knowledge import usable_for
    from scripts.release_scope_replay import CASES

    for key, request, label, expected in CASES:
        assert usable_for(row(1, version=label), f"What's in {request}?") == expected, key
    assert usable_for(row(1, version="2nd edition"), "What's in the second edition?")
    assert not usable_for(row(1, version="version 2"), "What's in edition 2?")
    assert not usable_for(row(1, version="edition 2"), "What changed from edition 1 to edition 2?")
    assert not usable_for(row(1, version="2.1 beta"), "What's in version 2.1?")
    contradictory = row(3, version="edition 2")
    contradictory.content = "The first edition lists a blue sign."
    assert not usable_for(contradictory, "What does the second edition list?")
    dated = row(4, as_of="2024-01-01")
    dated.content = "This handbook was published in 2024."
    assert not usable_for(dated, "What does the 2024 edition say?")
    assert usable_for(dated, "What was published in 2024?")
