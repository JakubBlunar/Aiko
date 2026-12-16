from contextlib import closing
from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.concepts.concept_view import concept_view_from
from app.core.concepts.selection_shadow import ShadowPool, compare, record_completed
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session.context_budget_selector import ContextCandidate
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.post_turn_mixin import PostTurnMixin
from scripts.review_concept_shadow import review


def _candidate(cid, label, score, *, pinned=False):
    concept = Concept(label=label, concept_id=cid, status="active", kind="trait")
    return ContextCandidate("concept", score, 36, cid, concept, pinned=pinned)


def _pool(candidates, live, **changes):
    args = dict(session="s", owner="mira", candidates=candidates, chosen=live,
                visible={c.payload.concept_id for c in live}, memory_ids=set(), blocked=set(),
                scope_states={}, contexts=set(), seeds=[], seed_candidates=[], hot=[], neighbors=[],
                activation_limit=0, minimum=.25)
    return ShadowPool(**{**args, **changes})


def test_three_comparisons_and_revision_guard(tmp_path):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    store = ConceptStore(db)
    host = SimpleNamespace(_chat_db=db, _concept_store=store, _user_id="mira", session_key="s",
                           _suppress_generalized_children=lambda rows: rows)
    music = _candidate(1, "Enjoys playing piano", .85)
    independent = _candidate(2, "Growing independence playing piano", .75)
    seed1 = _candidate(3, "Enjoys cinema", .9, pinned=True)
    seed2 = _candidate(4, "Likes piano lessons", .9, pinned=True)
    neighbor = _candidate(5, "Takes piano lessons only when invited", .6)
    with closing(MemoryStore(path)) as memories:
        host._memory_store = memories
        for cand in (music, independent, seed1, seed2, neighbor):
            concept = cand.payload
            assert store.add(concept) == concept.concept_id
        source = memories.add("Mira practiced an unfamiliar piece alone.", kind="fact",
                              embedding=np.array([1., 0.], dtype=np.float32))
        for cid in (1, 2):
            store.add_edge(ConceptEdge("memory", str(source.id), "concept", str(cid), "evidence"))
        for cid in (4, 5):
            store.add_edge(ConceptEdge("cluster", "7", "concept", str(cid), "evidence"))
        sample = _pool([music, independent, seed1], [music, seed1],
                       seeds=[3], seed_candidates=[seed1.payload, seed2.payload],
                       activation_limit=2)
        prompt = "I played the piano piece on my own."
        telemetry = SimpleNamespace(concept_shadow=sample)
        def finish(text):
            uid = db.add_message("s", "user", text)
            aid = db.add_message("s", "assistant", "Synthetic reply.")
            record_completed(host, telemetry, uid, aid, text)
            return json.loads(db.execute_fetchone("SELECT receipt FROM concept_selection_shadow "
                                                  "WHERE assistant_id=?", (aid,))[0])

        trial = finish(prompt + " Before lessons.")
        assert trial["live"] == [1] and trial["ranked"] == [2]
        assert trial["shadow_seeds"] == [4] and trial["shadow_neighbors"] == [5]
        assert trial["seeded"] == [5] and trial["estimated_tokens"] <= trial["budget"]
        # A seed can match the question without opening a useful new path.
        with patch("app.core.concepts.concept_view.ConceptView.activated",
                   side_effect=AssertionError("unexpected extra walk")):
            for covered in (replace(sample, memory_text="Upcoming piano lessons."),
                            replace(sample, hot=[7])):
                result = compare(host, covered, prompt + " Before lessons.", None)
                assert result["live_seeds"] == result["shadow_seeds"]
                assert result["seeded"] == result["ranked"]
                assert not result["extra_walk"]
        telemetry.concept_shadow = _pool([music, independent], [music])
        first = finish(prompt)
        assert first["combined"] == [2]
        # The previous ID fell outside the fresh pool. Its source is still current.
        telemetry.concept_shadow = _pool([music], [music])
        follow = "That was the part I was proud of."
        second = finish(follow)
        assert second["eligible_carry"] == [2] and second["combined"] == [2]
        assert second["common_leading_flex_ids"] == {"live": 1, "combined": 1}
        bare = compare(host, telemetry.concept_shadow, "Tell me more.", first)
        assert bare["eligible_carry"] == [2]
        for other in ("Actually, I meant something else.", "That reminds me of my new bike.",
                      "It was a red kayak."):
            assert not compare(host, telemetry.concept_shadow, other, first)["eligible_carry"]
        memories.update(source.id, content="A corrected fact.")
        assert not compare(host, telemetry.concept_shadow, follow, first)["eligible_carry"]
        report = review(db._get_conn())
        assert report["recorded_turns"] == 3 and report["alternate_graph_walks"] == 1
        assert report["turns_with_alternative_seed_choices"] == 1
        assert report["followups_with_reusable_concepts"] == 1
        assert report["examples"][0]["actual_reply"] == "Synthetic reply."
        assert review(db._get_conn(), version=1)["recorded_turns"] == 0
        assert review(db._get_conn(), version=5)["receipt_versions"] == {5: 3}


def test_cluster_continuity_rechecks_member_source_messages(tmp_path):
    path = tmp_path / "cluster.db"
    db = ChatDatabase(path)
    store = ConceptStore(db)
    concept = _candidate(1, "Enjoys playing piano", .8).payload
    store.add(concept)
    uid = db.add_message("s", "user", "I enjoy practicing piano.")
    with closing(MemoryStore(path)) as memories:
        source = memories.add("Mira enjoys piano.", "fact", np.ones(2, dtype=np.float32),
                              source_session="s", source_message_id=uid)
        members = [source.id]
        graph = SimpleNamespace(cluster_id_for=lambda mid: 3,
                                cluster_member_ids=lambda cid: members)
        host = SimpleNamespace(_chat_db=db, _concept_store=store, _topic_graph=graph,
                               _memory_store=memories)
        edge = ConceptEdge("cluster", str(source.id), "concept", "1", "evidence")
        store.add_edge(edge)
        view = concept_view_from(host)
        revision = view.selection_revision(concept, [edge])
        assert revision
        assert db.update_message_content(uid, "I enjoy listening to piano.")
        changed = view.selection_revision(concept, [edge])
        assert changed and changed != revision
        members.clear()
        assert view.selection_revision(concept, [edge]) is None


def test_real_assembly_messages_identical_and_preview_does_not_record(tmp_path):
    from tests.test_context_budget import RegionBuilderTests

    db = ChatDatabase(tmp_path / "chat.db")
    persona = tmp_path / "persona.txt"
    persona.write_text("You are Mira's companion.", encoding="utf-8")
    arms = []
    for enabled in (False, True):
        host, _ = RegionBuilderTests()._host()
        host._memory_settings.concept_selection_shadow_enabled = enabled
        asm = PromptAssembler(db, persona_path=persona)
        asm.set_relevant_context_provider(host.build_relevant_context)
        with patch.object(host._embedder, "embed", wraps=host._embedder.embed) as embeds:
            messages, telemetry = asm.assemble_with_budget(
                "s1", "Tell me about hiking", context_window=32768, response_budget=512,
                preview=True)
        assert (telemetry.concept_shadow is not None) == enabled
        assert "concept_shadow" not in telemetry.as_dict()
        arms.append((messages, telemetry.block_chars, embeds.call_count))
    assert arms[0] == arms[1]
    assert not db.execute_fetchall("SELECT receipt FROM concept_selection_shadow")


def test_post_turn_records_only_completed_pairs_and_preserves_receipt_on_retry(tmp_path):
    db = ChatDatabase(tmp_path / "post.db")
    host = SimpleNamespace(_chat_db=db, session_key="s",
                           _memory_settings=SimpleNamespace(concept_selection_shadow_enabled=True))
    uid = db.add_message("s", "user", "Hi.")
    aid = db.add_message("s", "assistant", "Hello.")
    telemetry = SimpleNamespace(concept_shadow=None, concepts_surfaced={"reason": "no_budget"})

    def post(eligible):
        PostTurnMixin._post_turn_inner_life(
            host, user_text="Hi.", reaction="neutral", user_message_id=uid,
            assistant_message_id=aid, telemetry=telemetry,
            turn_outcome=SimpleNamespace(learning_eligible=eligible, status="completed"
                                         if eligible else "aborted"))

    post(False)
    assert review(db._get_conn())["recorded_turns"] == 0
    post(True)
    telemetry.concepts_surfaced = {"reason": "changed_on_retry"}
    post(True)
    assert review(db._get_conn())["skipped"] == {"no_budget": 1}


def test_accepted_assembly_reaches_post_turn_review_without_shadow_exposure(tmp_path):
    from tests.test_context_budget import RegionBuilderTests

    db = ChatDatabase(tmp_path / "accepted.db")
    host, _ = RegionBuilderTests()._host()
    host._memory_settings.concept_selection_shadow_enabled = True
    host.session_key, host._user_id, host._chat_db = "s", "mira", db
    host._concept_store = store = ConceptStore(db)
    store.add(Concept(label="Enjoys hiking", kind="trait", status="active", confidence=.9,
                      embedding=np.array([1., 0., 0., 0.], dtype=np.float32)))
    persona = tmp_path / "persona.txt"
    persona.write_text("You are Mira's companion.", encoding="utf-8")
    asm = PromptAssembler(db, persona_path=persona)
    asm.set_relevant_context_provider(host.build_relevant_context)
    text = "Tell me about hiking"
    uid = db.add_message("s", "user", text)
    _, telemetry = asm.assemble_with_budget("s", text, context_window=32768, response_budget=512,
                                           current_user_message_id=uid)
    assert telemetry.concept_shadow is not None
    actual = list(host._last_surfaced_items)
    aid = db.add_message("s", "assistant", "What did you enjoy about the trail?")
    PostTurnMixin._post_turn_inner_life(host, user_text=text, reaction="neutral",
                                       user_message_id=uid, assistant_message_id=aid,
                                       telemetry=telemetry)
    assert review(db._get_conn())["compared_turns"] == 1
    assert actual == host._last_surfaced_items


def test_rank_skips_duplicate_evidence_and_respects_budget():
    from app.core.concepts.selection_shadow import _select

    repeated = _candidate(1, "Enjoys painting", .85)
    exception = _candidate(2, "Likes painting only when outdoors", .65)
    expensive = _candidate(3, "Enjoys painting landscapes", .95)
    expensive.tokens = 120
    edge = ConceptEdge("memory", "7", "concept", "1", "evidence")
    order, reasons = _select([repeated, exception, expensive], [repeated, exception], 72,
                             {"painting"}, {1: [edge], 2: [edge]}, {7}, {}, set())
    assert order == [2] and reasons == {2: "qualification"}


def test_lead_can_change_without_spending_a_selected_boundarys_slot_or_tokens():
    from app.core.concepts.selection_shadow import _select

    boundary = _candidate(1, "Ask before handling fragile pieces", .8)
    boundary.payload.kind = "boundary"
    affordable = _candidate(2, "Packing the vase", .7)
    expensive = _candidate(3, "Packing the vase for transport", .95)
    expensive.tokens = 40
    pool = [boundary, expensive, affordable]
    chosen = [boundary, affordable]
    order, _ = _select(pool, chosen, 72, {"packing", "vase", "transport"}, {}, set(), {}, set())
    assert order == [2, 1]
    order, _ = _select(pool, [boundary], 36, {"packing"}, {}, set(), {}, set())
    assert order == [1]


def test_empty_slots_and_semantic_matches_require_evidence():
    from app.core.concepts.selection_shadow import _select

    music = _candidate(1, "Plays the cello", .95)
    paints = _candidate(2, "Likes painting outdoors", .85)
    args = ([music, paints], [music], 36, {"landscapes"}, {}, set(), {}, set())
    assert _select(*args)[0] == []
    assert _select(*args, similarity={1: .5, 2: .6})[0] == []
    assert _select(*args, similarity={1: None, 2: .7})[0] == []
    assert _select(*args, similarity={1: .3, 2: .6}) == ([2], {2: "semantic"})
    assert _select(*args, similarity={1: .2, 2: .8}, focused=True)[0] == []
    assert _select(*args, similarity={1: .2, 2: .8}, bare=True)[0] == []


def test_pivot_drops_the_old_subject_even_with_a_shared_boundary(tmp_path):
    db = ChatDatabase(tmp_path / "turns.db")
    with closing(db._get_conn()):
        store = ConceptStore(db)
        host = SimpleNamespace(_chat_db=db, _concept_store=store, _user_id="mira",
                               session_key="s", _suppress_generalized_children=lambda rows: rows)
        guard = _candidate(1, "Ask before sharing drawings", .99)
        guard.payload.kind = "boundary"
        paper = _candidate(2, "Makes origami boats", .95)
        ink = _candidate(3, "Uses ink for landscape drawings", .85)
        pool = [guard, paper, ink]
        for c in pool:
            store.add(c.payload)
        sample = _pool(pool, pool)
        previous = {"combined": [2, 1], "revisions": {}, "live": [2, 1]}
        result = compare(host, sample, "The origami boats are done. "
                         "Look at this landscape in ink and my new drawings!", previous)
        assert result["focused_tail"] and not result["follow_up"]
        assert result["combined"] == [3, 1]
        assert result["live"] == [1, 2, 3]
        assert result["selection_outcome"] == "topical"
        neither = compare(host, sample, "New question. How do clarinets work?", result)
        assert neither["combined"] == [1]
        assert neither["selection_outcome"] == "boundaries_only"


def test_old_relative_label_yields_to_recurring_choice_and_empty_receipt_is_counted(tmp_path):
    from datetime import timedelta

    from app.core.infra import timephrase

    db = ChatDatabase(tmp_path / "relative.db")
    with closing(db._get_conn()):
        store = ConceptStore(db)
        host = SimpleNamespace(_chat_db=db, _concept_store=store, session_key="s")
        old = _candidate(1, "Practice cello tonight", .98)
        old.payload.created_at = (timephrase.utcnow() - timedelta(days=3)).isoformat()
        usual = _candidate(2, "Practice cello on Fridays", .8)
        for c in (old, usual):
            store.add(c.payload)
        sample = _pool([old, usual], [old, usual])
        assert compare(host, sample, "Practice cello tonight?", None)["combined"] == [2]
        text = "What makes glass transparent?"
        uid = db.add_message("s", "user", text)
        aid = db.add_message("s", "assistant", "Which material?")
        record_completed(host, SimpleNamespace(concept_shadow=sample), uid, aid, text)
        report = review(db._get_conn(), version=5)
        assert report["selection_outcomes"] == {"empty": 1}
        assert report["alternate_graph_walks"] == 0


def test_repeated_claim_does_not_spend_a_second_slot_or_erase_a_different_subject():
    from app.core.concepts.selection_shadow import _select

    original = _candidate(1, "Enjoys painting", .85)
    echo = _candidate(2, "Enjoys painting", .8)
    other = _candidate(3, "Enjoys painting", .75)
    other.payload.subject = "aiko"
    pool = [original, echo, other]
    args = (pool, pool, 108, {"painting"}, {}, set())
    assert _select(*args, {}, set())[0] == [1, 3]
    assert set(_select(*args, {2: "matched"}, set())[0]) == {1, 2, 3}
    pool[0] = replace(original, pinned=True)
    assert _select(*args, {}, {1})[0] == [3]
    assert _select(*args, {}, set())[0] == [2, 3]


def test_matched_scope_with_turn_overlap_leads_without_displacing_a_boundary():
    from app.core.concepts.selection_shadow import _select

    broad = _candidate(1, "Robin likes detailed study plans", .97)
    short = _candidate(2, "For study give just one hint", .6)
    other = _candidate(3, "Only chat casually", .8)
    guard = _candidate(4, "Ask before moving closer", .7)
    guard.payload.kind = "boundary"
    args = ([broad, short, other], [broad], 36, {"study"}, {}, set())
    scores = {1: .9, 2: .5, 3: .4, 4: .5}
    assert _select(*args, {2: "matched"}, set(), similarity=scores)[0] == [2]
    for states in ({2: "unknown_context"}, {3: "matched"}, {}):
        assert _select(*args, states, set(), similarity=scores)[0] == [1]
    tail = ([broad, short], [broad], 36, {"plans"}, {}, set(), {2: "matched"}, set())
    assert _select(*tail, opening={"study"}, similarity=scores)[0] == [2]
    assert _select(*tail, similarity=scores)[0] == [1]
    pool = [broad, short, guard]
    assert _select(pool, [guard], 36, {"study"}, {}, set(), {2: "matched"}, set(),
                   similarity=scores)[0] == [4]


def test_extra_walk_must_contribute_a_new_observation_in_the_replay(tmp_path):
    from scripts import scope_graph_replay as replay

    model = SimpleNamespace(embed=lambda _: np.array([1., 0.], dtype=np.float32))
    args = SimpleNamespace(seed=71)
    seen = []
    for case in replay.examples():
        label, mode = case[:2]
        if mode not in {"missing", "echo", "unrelated"}:
            continue
        db = ChatDatabase(tmp_path / f"{label}-{mode}.db")
        with closing(db._get_conn()), patch.object(replay, "answer", return_value=""):
            result = replay.evaluate(db, None, args, model, *case)
        seen.append((label, mode))
        assert result["walk"] == (mode == "missing")
        assert result["added"] == int(mode == "missing")
        assert result["cost"][0] >= result["cost"][1]
    assert len(set(seen)) == 6
