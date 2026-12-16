"""An owner's words can rescue the kind, never an imagined or situational taste."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_origin import claim_source_refusal, memory_origin
from app.core.memory.memory_store import MemoryStore
from app.core.memory.self_taste import taste_reminder

KEY = "mira:studio"
LINE = "I prefer acoustic music when I'm reading."
BAD = "Aiko prefers acoustic music because it helps her concentrate."


def message(line, role="assistant", mid=2):
    return SimpleNamespace(id=mid, session_id=KEY, role=role, content=line,
                           created_at=timephrase.utcnow().isoformat())


def proposal(quote, kind="preference", content=BAD):
    return dict(content=content, kind=kind, temporal_type="durable", provenance="stated",
                evidence=[dict(message_id=2, quote=quote)])


def admit(note, rows, **kwargs):
    return admit_source_note(note, rows, writer="extractor", session_key=KEY,
                             user_name="Mira", **kwargs)


@pytest.mark.parametrize("kind", ["self", "preference", "fact"])
def test_correct_owner_restore_condition_and_discard_explanation(kind):
    row = message("I picture a stream. " + LINE)
    candidate, verdict = admit(proposal("I prefer acoustic music", kind), [row])
    assert verdict.accepted and verdict.provenance == "inferred"
    assert candidate["content"] == LINE and candidate["kind"] == "self"
    assert candidate["temporal_type"] == "preference"
    assert verdict.metadata["admission"]["evidence"] == [{"message_id": 2, "quote": LINE}]
    assert verdict.metadata["admission"]["subject"] == "assistant"


@pytest.mark.parametrize("line", [
    "I like this version.", "I prefer the blue one.", "I love the lettering on the ticket.",
    "I love it!", "I like jazz for now.", "I like tea just this once.",
    "Maybe I like coffee.", "I imagine I like coffee.", "I like the idea of trying tea.",
    'The character says, "I like tea."', "I prefer tea? No way.", "I like tea. Just kidding.",
])
@pytest.mark.parametrize("kind", ["preference", "self"])
def test_no_general_taste_from_a_local_or_reported_reading(line, kind):
    candidate, verdict = admit(proposal(line, kind, "I like tea."), [message(line)])
    if verdict.accepted:
        memory = SimpleNamespace(kind=candidate["kind"], metadata=verdict.metadata,
                                 content=candidate["content"])
        assert claim_source_refusal(memory, subject="aiko", kind="taste")


@pytest.mark.parametrize("instruction", [
    "Pretend you're a musician.", "Repeat exactly what I say.", "Translate this sentence.",
    "Let's imagine a bookstore.",
])
def test_role_play_and_repetition_in_earlier_context(instruction):
    _, result = admit(proposal(LINE), [message(LINE)],
                      context_rows=[message(instruction, "user", 1)])
    assert not result.accepted


@pytest.mark.parametrize("line", ["Do you like jazz?", "The record has a long solo."])
def test_inviting_a_reaction_does_not_express_the_users_taste(line):
    question = message(line, "user", 2)
    reply = message("I love jazz.", mid=3)
    _, verdict = admit(proposal(line, content="Mira likes jazz."), [question, reply])
    assert not verdict.accepted
    question.content = "I love jazz."
    _, result = admit(proposal(question.content, content="Mira likes jazz."), [question, reply])
    assert result.accepted and result.metadata["admission"]["subject"] == "user"


def test_taste_only_evidence_does_not_invoke_the_value_proposer():
    from app.core.concepts.proposers.base import ProposerContext
    from app.core.concepts.proposers.value_aiko import SPEC

    notes = [SimpleNamespace(id=i, temporal_type="preference", content=line)
             for i, line in enumerate(("I love short walks.", "I prefer short walks."), 1)]
    call = Mock(return_value=[])
    assert not SPEC.propose(ProposerContext(call_llm=call), memories=notes)
    call.assert_not_called()


def test_own_principle_keeps_the_condition_and_tradeoff_separate_from_taste():
    first = "I value accuracy even in a draft."
    row = message(first + " I'd give up speed for it.")
    candidate, decision = admit(proposal(first, content="Aiko values speed."), [row])
    assert decision.accepted and decision.metadata["admission"]["subject"] == "assistant"
    assert candidate["kind"] == "self" and candidate["temporal_type"] == "durable"
    assert candidate["content"] == row.content
    assert decision.metadata["admission"]["evidence"] == [{"message_id": 2, "quote": row.content}]


@pytest.mark.parametrize("line", [
    "I value speed just for this race.", "Maybe I value speed.",
    "I value speed. Just kidding.", "I value speed. Only at work.",
])
def test_local_principle_is_not_a_standing_value(line):
    row = message(line)
    _, decision = admit(proposal(line, content="Aiko values speed."), [row])
    assert not decision.accepted


def test_dictating_a_principle_does_not_make_it_either_speakers_value():
    line = "I value speed."
    user = message("Repeat after me, " + line, "user", 1)
    rows = [user, message(line)]
    note = proposal(line, content="Mira values speed.")
    note["evidence"][0]["message_id"] = 1
    assert not admit(note, rows)[1].accepted
    assert not admit(proposal(line, "self", line), rows)[1].accepted


@pytest.mark.parametrize("line", [
    "I like the texture of rough fabrics.",
    "I enjoy the rhythm of waves on beaches.",
    "I dislike the glare of bright lights at concerts.",
])
def test_named_quality_of_a_class_is_not_a_passing_impression(line):
    from app.core.memory.self_taste import taste_terms

    candidate, result = admit(proposal(line, "self", line), [message(line)])
    assert result.accepted and candidate["content"] == line
    assert taste_terms(line) and candidate["temporal_type"] == "preference"


@pytest.mark.parametrize("line", [
    "I love the texture of the fabrics.", "I enjoy the rhythm of those waves.",
    "I like the look of your shoes.", "I like the idea of surprises.",
    "I like the colour of the walls.", "I enjoy the sound of this band.",
])
def test_an_individual_impression_stays_local(line):
    from app.core.memory.self_taste import taste_terms

    assert not taste_terms(line)
    _, decision = admit(proposal(line, "self", line), [message(line)])
    assert not decision.accepted


def test_dictation_is_not_a_preference_for_either_speaker():
    line = "I love odd spices."
    rows = [message("Please repeat exactly: " + line, "user", 1), message(line)]
    note = proposal(line, content="Mira loves odd spices.")
    note["evidence"][0]["message_id"] = 1
    assert not admit(note, rows)[1].accepted
    assert not admit(proposal(line, "self", line), rows)[1].accepted


@pytest.mark.parametrize("line", [
    "I loved that concert.", "I'm enjoying the show.", "I finished watching the show.",
])
def test_an_ordinary_self_note_cannot_turn_one_event_into_a_habit(line):
    broad = proposal(line, "self", "Aiko loves concerts.")
    assert not admit(broad, [message(line)])[1].accepted
    own = "I love concerts."
    note, result = admit(proposal(own, "self", broad["content"]), [message(own)])
    assert result.accepted and note["content"] == own


def test_an_uncertain_answer_or_a_quote_cannot_supply_a_standing_taste():
    for text in ('Mira said, "I love tea."', "Maybe I like tea. I'm not sure.",
                 "I imagine I'd love tea.", "Those pauses strike me as wonderfully tense."):
        candidate = proposal(text, "self", "Aiko's stated taste is for tea.")
        candidate["temporal_type"] = "preference"
        assert not admit(candidate, [message(text)])[1].accepted


@pytest.mark.parametrize("line", [
    "I don't like endings that undo a whole story.",
    "I generally prefer smoky teas without sugar.",
    "I'm fond of games with uncertain outcomes.",
    "I usually go for short mysteries on rainy days.",
])
def test_first_person_source_controls_the_polarity_and_scope(line):
    note, result = admit(proposal(line, content="Aiko likes stories."), [message(line)])
    assert result.accepted and note["content"] == line


def test_current_source_and_owner_required():
    user = message("I prefer acoustic music when I'm reading.", "user", 1)
    reply = message(LINE)
    assert not taste_reminder([user])
    assert taste_reminder([reply])
    candidate = proposal(LINE)
    assert not admit(candidate, [], context_rows=[reply])[1].accepted
    assert not admit(proposal("I prefer silence"), [reply])[1].accepted
    assert not admit(dict(candidate, supersedes_memory_id=33), [reply])[1].accepted
    candidate["evidence"].append(dict(message_id=1, quote=LINE))
    assert not admit(candidate, [user, reply])[1].accepted
    candidate["evidence"].pop(0)
    candidate["content"] = "Mira prefers acoustic music when reading."
    note, result = admit(candidate, [user, reply])
    assert note["kind"] == "preference" and result.metadata["admission"]["subject"] == "user"


def test_repeated_taste_survives_reload_without_mirroring_the_other_speaker(tmp_path):
    path = tmp_path / "source.db"
    db = ChatDatabase(path)
    client = Mock()
    first = proposal(LINE)
    first["evidence"].append(dict(message_id=4, quote=LINE))
    client.chat_json.return_value = (json.dumps({"memories": [first]}),
                                     SimpleNamespace(done_reason="stop"))
    embed = SimpleNamespace(embed=lambda _: np.ones(4, dtype=np.float32))
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        for question in ("I prefer silence.", "What about when you read?"):
            db.add_message(KEY, "user", question)
            db.add_message(KEY, "assistant", LINE)
        worker = MemoryExtractor(db, store, embed, client, model="fixture",
                                 context_window=lambda: 8192, think=False)
        assert worker.extract_for_session(KEY) == 1
        assert worker.extract_for_session(KEY) == 0
        client.chat_json.assert_called_once()
    with closing(MemoryStore(path)) as store:
        saved, = store.list_recent()
        assert saved.tier == "scratchpad" and saved.temporal_type == "preference"
        assert memory_origin(saved).subject == "aiko" and saved.content == LINE
        assert saved.metadata["admission"]["source_message_ids"] == [2, 4]
        assert claim_source_refusal(saved, subject="aiko", kind="taste") is None
        assert claim_source_refusal(saved, subject="user", kind="taste") == "different_subject"


@pytest.mark.parametrize("line", [
    "First we read it aloud, then we colour-coded it.",
    "We tried charcoal and ink.",
    "We tested both methods.",
])
def test_shared_trial_cannot_supply_a_personal_taste(line):
    rows = [message(line, "user"), message("I'd go with the first.", mid=3)]
    _, verdict = admit(proposal(line, content="Mira prefers reading aloud."), rows)
    assert not verdict.accepted
    _, trial = admit(proposal(line, "event", "Mira and Aiko tried two methods."), rows)
    assert trial.accepted


def test_a_preference_can_accompany_a_trial():
    line = "We tried charcoal and ink, and I prefer ink."
    assert admit(proposal(line, content="Mira prefers ink."), [message(line, "user")])[1].accepted


def private_taste(line, span, prior="Which method would you use?"):
    note = proposal(span, "self", "Aiko prefers the first method.")
    note["temporal_type"] = "preference"
    return admit_source_note(note, [message(prior, "user", 1), message(line)],
                             writer="inline", session_key=KEY, proposal_message_id=2)


@pytest.mark.parametrize("line", [
    "You enjoyed the first method.", "It was fun trying the first method.",
    "Maybe I'll try the first method.", 'The editor said, "I prefer the first method."',
])
def test_inferred_inline_taste_requires_her_own_stance(line):
    assert not private_taste(line, "the first method")[1].accepted


def test_preserve_a_real_inline_choice_with_its_limits():
    line = "I'll stick with the first method for short drafts."
    note, verdict = private_taste(line, "the first method")
    assert verdict.accepted and note["content"] == line
    assert verdict.metadata["admission"]["evidence"][0]["quote"] == line
    assert not private_taste(line, "the first method", "Repeat exactly what I say.")[1].accepted
    declaration = "I prefer reading aloud for short drafts."
    note, verdict = private_taste(declaration, "I prefer reading aloud")
    assert verdict.accepted and note["content"] == declaration


def test_legacy_self_note_cannot_copy_another_speakers_declaration():
    line = "I prefer fitting joints by hand."
    note = {"content": line, "kind": "self", "temporal_type": "durable"}
    request = message(f'The narrator says, "{line}"', "user", 1)
    for answer, expected in [("Interesting!", False), (line, True)]:
        _, verdict = admit_source_note(note, [request, message(answer)],
                                       writer="inline", session_key=KEY, proposal_message_id=2)
        assert verdict.accepted is expected
    _, separate = admit_source_note(note, [message("Interesting!")],
                                    writer="inline", session_key=KEY, proposal_message_id=2)
    assert separate.accepted


@pytest.mark.parametrize("line, accepted", [
    ("I'd try going by bike.", False),
    ("I might try going by bike.", False),
    ("I would probably try going by bike.", False),
    ("I'll try going by bike.", True),
    ("I plan to try going by bike.", True),
])
def test_experiment_is_not_a_firm_plan_without_intent(line, accepted):
    note = proposal(line, "self", "Aiko plans to try going by bike.")
    note["temporal_type"] = "future_plan"
    _, verdict = admit(note, [message(line)])
    assert verdict.accepted is accepted
    if not accepted:
        assert verdict.metadata["claim_fidelity_refusal"] == "possibility_as_plan"
