from contextlib import closing
from types import SimpleNamespace

import pytest

from app.core.concepts.proposers.base import FocusCluster, ProposerContext
from app.core.concepts.proposers.taste_aiko import incidental_topic, propose_taste_aiko
from app.core.conversation.association_view import (
    ASSOCIATION, CONTRACTS, CORRECTED, POSSIBLE, SEPARATE_FEELING, UNKNOWN_FEELING,
    association_contract, immediate_view, recalled_view, reported_cause, without_feeling_question,
)
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.association_turn_replay import NOW, cases


@pytest.mark.parametrize("line,incidental", [
    ("Sol assumed the speckles were painted.", True),
    ("Just this once, Sol prefers an abstract cover.", True),
    ("Sol likes ink for this workshop only.", True),
    ("Just for this evening I prefer something loud.", True),
    ("Sol prefers to read aloud as a one-off.", True),
    ("Sol enjoys ink, but just this once she chose chalk.", False),
    ("Sol prefers to read aloud whenever she can.", False),
    ("Sol enjoys chalk not just this once.", False),
    ("Robin checked the label. The pattern was printed.", True),
    ("Sol mentioned the paper with Robin.", True),
    ("Sol enjoys shapes that remind her of handwriting.", False),
    ("Sol guessed it was carved. She likes the uneven edge.", False),
    ("Sol keeps coming back to the ripples in the grain.", False),
    ("Sol assumed it was carved but the flowing lines made her smile.", False),
])
def test_taste_does_not_depend_on_a_bare_explanation(line, incidental):
    context = SimpleNamespace(assistant_name="Sol", user_name="Robin")
    assert incidental_topic(FocusCluster(1, "Pattern", 1, line), context) == incidental
    assert not incidental_topic(FocusCluster(1, "Pattern", 3, line), context)
    assert not incidental_topic(FocusCluster(1, "Pattern", 1, line, "More details"), context)


def test_a_topic_cannot_double_as_an_independent_memory():
    def propose(system, user):
        return [dict(label="enjoy patterns", evidence_cluster_reps=[3], evidence_memory_ids=[3])]

    ctx = ProposerContext(call_llm=propose)
    assert not propose_taste_aiko(ctx, cluster_index=[(3, "a", 1), (4, "b", 1)])


def test_comparison_followup_needs_an_immediate_image_and_a_question_about_it():
    from app.core.conversation.association_view import INFERENCE, RECHECK, REVISIT
    from scripts.independent_association_replay import LIMITS

    for name, (history, question) in LIMITS.items():
        expected = REVISIT
        if name in {"unknown", "inference"}:
            expected = INFERENCE
        if name in {"gone", "notes_gone"}:
            expected = RECHECK
        assert immediate_view(question, history[-1][1], observation=history[0][1]) == expected
        assert not immediate_view(question, "The order was interesting.")
        assert not immediate_view("Anyway, " + question, history[-1][1])
    earlier = "It reminds me of the two sides of a coin."
    assert not immediate_view("Does the washing machine still work?", earlier)
    for issue in ("The reasons were different.", "The tickets were different."):
        text = f"I was wrong. {issue} Does the comparison still hold?"
        assert immediate_view(text, earlier, observation="Two coins match.") == REVISIT
    assert not immediate_view("I like the comparison.", earlier)
    assert not immediate_view("Can you suggest a metaphor?", earlier)


def test_immediate_update_is_scoped_and_never_tells_her_which_image_to_like():
    previous = "I thought it was hand painted. The pattern reminds me of reeds."
    assert immediate_view("Maybe the pattern was printed.", previous) == POSSIBLE
    assert immediate_view("Actually, the pattern was printed.", previous) == CORRECTED
    assert not immediate_view("Anyway, I checked the pattern.", previous)
    assert not immediate_view("I checked the bus times.", previous)
    assert not immediate_view("Actually, the pattern was printed.", "I loved the pattern.")
    ask = " Does it still remind you of reeds?"
    assert immediate_view("Maybe the pattern was printed." + ask, previous) == POSSIBLE
    assert immediate_view("I checked. The pattern was printed." + ask, previous) == CORRECTED
    assert not immediate_view("I checked the bus times." + ask, previous)
    assert not immediate_view("Maybe the pattern was printed. Is it?" + ask, previous)
    assert not immediate_view("Maybe the pattern was printed. Does it still remind you of "
                              "ice?", previous)
    assert all(len(k) >= len(v) + 2 for k, v in CONTRACTS.items())


@pytest.mark.parametrize("fixture", [c for c in cases() if c[3]])
def test_archive_keeps_the_two_speakers_and_their_evidence_separate(tmp_path, fixture):
    name, earlier, update, question = fixture
    db = ChatDatabase(tmp_path / "view.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        db.add_message("m:past", "assistant", earlier)
        db.add_message("m:past", "user", update)
        db.add_message("other:past", "assistant", earlier + " Foreign.")
        db.add_message("m:noremember", "user", update + " Hidden.")
        if name == "retracted":
            db.add_message("m:past", "assistant", "I dislike the hollow sound now.")
        result = recalled_view(question, db, "m", "m:new", None)
        if name == "opinion":
            assert result == UNKNOWN_FEELING
            return
        assert result.startswith(ASSOCIATION)
        assert earlier in result and update in result
        assert "Foreign" not in result and "Hidden" not in result
        assert ("cause remains unknown" in result) == (name == "tentative")
        assert ("Their reaction is unknown" in result) == (name != "held")
        assert ("Your enjoyment is unknown" in result) == (name == "neutral")
        assert ("LATER reaction" in result) == (name == "retracted")
        assert not recalled_view(question, db, "m", "m:noremember", None)
        if name in ("clear", "tentative", "neutral", "map"):
            instruction, _, detail = result.partition("\n")
            assert instruction == SEPARATE_FEELING
            contract = association_contract(instruction, detail)
            assert ("do not know the cause" in contract) == (name == "tentative")
            assert ("cannot remember expressing" in contract) == (name == "neutral")
            assert "did i" not in without_feeling_question(question).lower()
            quoted = reported_cause(without_feeling_question(question), detail)
            assert bool(quoted) == (name in ("clear", "map"))
            if quoted:
                assert update.split(". ")[1] in quoted
                assert not reported_cause("What did you like?", detail)
                assert not reported_cause(question, detail.replace('"user"', '"assistant"'))
                assert not reported_cause(question, detail.replace(update, update + " More."))
                assert not reported_cause(question, detail.replace(update, "Maybe " + update))


def test_a_separate_user_reaction_does_not_replace_the_correction(tmp_path):
    db = ChatDatabase(tmp_path / "separate.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        db.add_message("m:a", "assistant", "I like the ridges. They remind me of sand dunes.")
        db.add_message("m:a", "user", "I checked. The ridges came from a roller.")
        db.add_message("m:a", "user", "I love the ridges too.")
        view = recalled_view("What made the ridges, and did I like them?", db, "m", "m:b", None)
        assert "roller" in view and "love the ridges" in view
        assert "Their reaction is unknown" not in view
        assert not view.startswith(SEPARATE_FEELING)
        assert not recalled_view("How was the paper made?", db, "m", "m:b", None)
        assert not recalled_view("I got the job!", None, "m", "m:b", None)


def test_prior_user_reaction_counts_but_a_guess_alone_does_not_route(tmp_path):
    db = ChatDatabase(tmp_path / "earlier.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        db.add_message("m:a", "user", "I dislike the ridges.")
        db.add_message("m:a", "assistant", "I guessed the ridges were cut by hand.")
        question = "Did I like the ridges?"
        assert not recalled_view(question, db, "m", "m:b", None)
        db.add_message("m:a", "assistant", "I like the ridges. They remind me of sand dunes.")
        view = recalled_view(question, db, "m", "m:b", None)
        assert "I dislike the ridges." in view and "Their reaction is unknown" not in view


def test_association_uses_shared_discussion_without_implying_shared_experience():
    seen = []

    def propose(system, user):
        seen.append((system, user))
        return []

    ctx = ProposerContext(call_llm=propose, assistant_name="Sol", user_name="Robin")
    rows = [FocusCluster(3, "Rock", 1, "Sol loves grain that reminds her of waves."),
            FocusCluster(4, "Wood", 1, "Sol likes the waves in wood grain.")]
    propose_taste_aiko(ctx, focus_clusters=rows, cluster_index=[(3, "Rock", 1), (4, "Wood", 1)])
    system, request = seen[0]
    assert "talking with Robin" in system and "did it together" in system
    assert "common image" in request and "topics 3 and 4" in request
    # Naming the IDs to compare is useful. A filled-in citation list
    # primed the model to cite both even for unrelated pleasures.
    assert "evidence_cluster_reps=[3, 4]" not in request
    assert "evidence_cluster_reps" in system and "evidence_memory_ids" in system
