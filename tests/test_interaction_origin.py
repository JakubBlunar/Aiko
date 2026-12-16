"""L95. An invitation and a reply constitute one occasion, not two votes."""
import pytest

from app.core.concepts.concept_synthesis_routing import SynthesisCallFailed
from app.core.concepts.concept_applicability import current_contexts, scope_sources_valid
from app.core.concepts.interaction_origin import interaction_context
from app.core.concepts.proposers.base import NarrativeCandidate, ProposerContext
from app.core.concepts.proposers.communication_style_user import SPEC as STYLE
from app.core.concepts.proposers.narrative_relationship import SPEC as STORY
from app.core.concepts.proposers.generalization_aiko import SPEC as SELF
from tests.test_concept_synthesis_worker import MemStub
from tests.test_generalization_reviews import harness


def fixture(replies, kind="self_tagged"):
    h = harness(lambda *_: {"concepts": []})
    h.worker._routing_begin({})
    h.mem._get_conn = h.db._get_conn
    rows = []
    for i, reply in enumerate(replies, 1):
        session = f"fiction:{i}"
        h.db.add_message(session, "assistant", "Shall I open with a riddle?")
        h.db.add_message("elsewhere", "assistant", "Completely unrelated.")
        mid = h.db.add_message(session, "user", reply)
        row = MemStub(i, f"During round {i} they opened with a riddle.", kind, 0.9)
        row.source_message_id = mid
        row.source_session = session
        h.mem._by_id[i] = row
        rows.append(row)
    return h, rows


@pytest.mark.parametrize("reply, keep", [
    ("Sure, let's do that.", False), ("Yes!", False), ("Let's skip that this time.", False),
    ("Yes, I prefer a riddle at the start of every game.", True),
    ("Please start each game with a riddle.", True),
])
def test_repeated_uptake_cannot_establish_style(reply, keep):
    h, rows = fixture([reply] * 3)

    def respond(system, user):
        assert "introduced the format" in system
        assert user.count("Shall I open with a riddle?") == 3
        assert "Completely unrelated" not in user
        return [{"label": "Start games with a riddle.", "evidence_memory_ids": [1, 2, 3],
                 "rationale": "Repeated ritual.", "confidence": 0.8}]

    result = h.worker._capture_proposer(STYLE).propose(ProposerContext(respond), memories=rows)
    assert bool(result) == keep
    if keep:
        assert result[0].evidence == [("memory", str(i)) for i in [1, 2, 3]]


def test_context_revision_checked_before_acceptance():
    h, rows = fixture(["Go ahead."])

    def respond(system, user):
        h.db.execute_commit("UPDATE messages SET content='Revised' WHERE role='assistant'")
        return []

    with pytest.raises(SynthesisCallFailed, match="exchange changed"):
        h.worker._capture_proposer(STYLE).propose(ProposerContext(respond), memories=rows)


def test_shared_story_uses_the_same_dialogue_without_new_evidence():
    h, rows = fixture(["Go ahead.", "Sure!", "That wraps up the game."], "shared_moment")
    arc = NarrativeCandidate(1, "Games", "relationship", rows)

    def respond(system, user):
        assert "closed joint story" in system
        assert "Shall I open with a riddle?" in user
        return [{"arc_index": 0, "closed": True, "label": "They played three rounds of riddles.",
                 "evidence_memory_ids": [1, 2, 3], "confidence": 0.7,
                 "rationale": "Aiko offered the opener and Robin joined in."}]

    result, = h.worker._capture_proposer(STORY).propose(ProposerContext(respond), candidates=[arc])
    assert result.evidence == [("memory", str(i)) for i in [1, 2, 3]]


def test_no_impact_on_explicit_requests_or_unrelated_subsystems():
    h, rows = fixture(["For games, start with a riddle."], "preference")
    assert interaction_context(STYLE, h.mem, {1: rows[0]}) is None
    assert interaction_context(SELF, h.mem, {1: rows[0]}) is None


@pytest.mark.parametrize("replies,keep", [
    (["Please use a short checklist for the pier.",
      "Please use a short checklist for the museum."], True),
    (["Sounds good.", "Yes. When planning outings, I prefer a short checklist."], True),
    (["Sure.", "Sure."], False),
    (["Please use a short checklist.", "I prefer a map."], False),
    (["Please skip a short checklist."] * 2, False),
    (["Please use a short checklist only if I ask."] * 2, False),
])
def test_scoped_style_needs_the_requested_format_in_the_speakers_own_words(replies, keep):
    h, rows = fixture(replies)
    for row in rows:
        row.content = "When planning outings, Aiko and Robin used a short checklist."
    ctx = ProposerContext(lambda *_: [{"format": "a short checklist"}], user_name="Robin")
    result = h.worker._capture_proposer(STYLE).propose(ctx, memories=rows)
    assert bool(result) == keep
    if keep:
        line, = result
        assert "Robin" in line.label and "a short checklist" in line.label
        assert line.applicability["contexts"][0]["name"] == "planning outings"
        assert ("memory", "2") in line.evidence
        assert (("memory", "1") in line.evidence) == replies[0].startswith("Please")
        assert scope_sources_valid(line.applicability, h.mem)
        assert current_contexts("Can we plan an outing?", scope=line.applicability)
        for absent in ("That outing was fun.", "Let's not plan an outing.",
                       'She asked "Can we plan an outing?"', "Let's plan dinner."):
            assert not current_contexts(absent, scope=line.applicability)
        h.db.execute_commit("DELETE FROM messages WHERE session_id='fiction:2' AND role='user'")
        assert not scope_sources_valid(line.applicability, h.mem)


@pytest.mark.parametrize("utterance,keep", [
    ("Please hold the paper. I fold the corners myself.", False),
    ("Please hold the paper and fold the corners.", True),
    ("I fold one corner. Please fold the other.", True),
])
def test_boundary_sees_original_utterance_and_refuses_speaker_reversal(utterance, keep):
    from app.core.concepts.proposers.boundary_user import SPEC

    h, rows = fixture([utterance])

    def respond(system, user):
        assert utterance in user and "Keep each limit" in system
        return [{"label": "Hold the paper and fold the corners for Mira.",
                 "evidence_memory_ids": [1], "rationale": "A utterance.", "confidence": 0.8}]

    result = h.worker._capture_proposer(SPEC).propose(ProposerContext(respond), memories=rows)
    assert bool(result) == keep


def test_scoped_wording_is_bound_to_speaker_and_withdrawal_is_not_a_prohibition():
    from app.core.concepts.proposers.boundary_user import SPEC

    words = "For school plays, please open with a poem."
    h, rows = fixture([words, "I withdraw the riddle request."])

    def respond(system, user):
        assert "During round" not in user
        return [{"label": label, "evidence_memory_ids": [i], "confidence": 0.8,
                 "rationale": "Standing guide."}
                for i, label in enumerate(["Have Mira read softly.", "Never tell a riddle."], 1)]

    ctx = ProposerContext(respond, user_name="Mira")
    result, = h.worker._capture_proposer(SPEC).propose(ctx, memories=rows)
    assert result.label == f'Mira asked “{words}”'
    assert h.worker._routing_stats["withdrawn_request"] == 1


def test_scoped_request_preserves_who_does_the_second_step():
    from app.core.concepts.proposers.boundary_user import SPEC

    words = "When we cook, please wash the fruit. I cut it myself."
    h, rows = fixture([words])

    def respond(system, user):
        return [{"label": "Have Mira wash fruit.", "evidence_memory_ids": [1],
                 "confidence": 0.8, "rationale": "A reusable preference."}]

    ctx = ProposerContext(respond, user_name="Mira")
    result, = h.worker._capture_proposer(SPEC).propose(ctx, memories=rows)
    assert result.label == ('Mira asked “When we cook, please wash the fruit.” '
                            'and added “I cut it myself.”')


def test_planning_invitation_needs_the_whole_topic_and_user_initiative():
    h, rows = fixture(["Please use a short checklist for the pier.",
                       "Please use a short checklist for the museum."])
    for row in rows:
        row.content = "When planning gallery visits, Aiko and Robin used a short checklist."
    ctx = ProposerContext(lambda *_: [{"format": "a short checklist"}], user_name="Robin")
    guide, = h.worker._capture_proposer(STYLE).propose(ctx, memories=rows)

    def matches(text):
        return "planning gallery visits" in current_contexts(text, scope=guide.applicability)

    assert matches("Any ideas for our next gallery visit?")
    assert matches("What should we plan for a visit to the gallery?")
    for text in ("Any ideas for a visit?", "Any ideas for a gallery opening?",
                 "Any ideas for the gallery or a visit to the pier?",
                 "Any ideas for a cancelled gallery visit?", "I liked that gallery visit.",
                 'Mira asked "Any ideas for a gallery visit?"', "Any ideas for last visit?"):
        assert not matches(text)
    from app.core.concepts.concept_applicability import scope_hint

    assert "Optional format" in scope_hint(guide.applicability)
    independent = dict(guide.applicability)
    independent.pop("interaction_sources")
    assert "Optional format" not in scope_hint(independent)
    assert not current_contexts("Any ideas for a gallery visit?", scope=independent)


def test_missing_article_can_be_restored_only_from_the_request_and_note():
    from app.core.concepts.interaction_origin import StyleChoice

    def choice(earlier):
        return StyleChoice({i: ("planning walks", "When planning walks,",
                                "We used an illustrated map.", "an illustrated map for the pier.",
                                False, [earlier]) for i in (1, 2)})

    def read(phrase, earlier="What about the pier?"):
        return choice(earlier).resolve([{"format": phrase}], "Sam")

    line, = read("illustrated map")
    assert line["label"] == "Sam has asked for an illustrated map when planning walks."
    assert not read("map")
    assert not read("illustrated")
    assert not read("illustrated map", "Shall I use the illustrated map?")


@pytest.mark.parametrize("arm", ["closed", "open", "correct", "pref"])
def test_answer_length_and_requested_length_have_different_authors(arm):
    from scripts.answer_length_replay import exchanges

    dialogue = list(exchanges("garden", arm))
    h, rows = fixture([reply for _, reply, _ in dialogue])
    for row, (lead, _, note) in zip(rows, dialogue, strict=True):
        row.content = note
        h.db.execute_commit("UPDATE messages SET content=? WHERE session_id=? "
                            "AND role='assistant'", (lead, row.source_session))

    def respond(system, user):
        if "exact phrase" in system:
            return [{"format": "short replies"}]
        return [{"label": "Keep replies brief when planning garden visits",
                 "confidence": .8, "evidence_memory_ids": [1, 2, 3],
                 "rationale": "Repeated short answers."}]

    ctx = ProposerContext(respond, user_name="Robin")
    proposed = h.worker._capture_proposer(STYLE).propose(ctx, memories=rows)
    if arm == "pref":
        line, = proposed
        assert line.evidence == [("memory", "3")]
        assert scope_sources_valid(line.applicability, h.mem)
        h.db.execute_commit("UPDATE messages SET content='Actually no.' WHERE id=?",
                            (rows[-1].source_message_id,))
        assert not scope_sources_valid(line.applicability, h.mem)
    else:
        assert not proposed
