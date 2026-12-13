import pytest

from app.core.conversation.temporary_comparison import PLAY, comparison_answer, play_task
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.shared_shorthand import admit_shorthand
from scripts.comparison_game_cases import ASK, K119, START
from tests.test_shared_shorthand import candidate, message


@pytest.mark.parametrize("case,history,question,_", K119)
def test_current_mapping_only(case, history, question, _):
    prior = tuple(text for _, role, text in reversed(history) if role == "user")
    result = comparison_answer(question, prior)
    assert (result.guidance == PLAY) == (case == "infer")
    expected = {"original": "Your grant application.", "corrected": "Your tax return.",
                "plain": "Your tax return.", "second": "The rent payment.",
                "play": "The soup first — your grant application."}
    assert result.reply == expected.get(case, "")


def test_recalled_swap_uses_earlier_frame_without_turning_it_into_an_ownership_claim(tmp_path):
    from contextlib import closing

    from app.core.infra.chat_database import ChatDatabase
    from app.core.rag.rag_store import MessageRecord, RagHit
    from app.core.rag.recall_format import format_block
    from scripts.comparison_game_cases import SWAP

    db = ChatDatabase(tmp_path / "old.db")
    with closing(db._get_conn()):
        def recall(text, session="story"):
            mid = db.add_message(session, "user", text)
            row = MessageRecord(str(mid), session, mid, "user", text, "2026-11-12T12:00:00Z")
            return format_block([RagHit("message", 1, row)], chat_db=db)

        assert "figurative" in recall(START)
        db.add_message("story", "assistant", "Okay.")
        detail = " My application deadline is December 10."
        response = recall(SWAP[2][2] + detail)
        assert "figurative" in response and response.count(" said: ") == 1
        assert detail.strip() in response
        assert "figurative" not in recall(SWAP[2][2], "other")
        assert "figurative" not in recall("Drop the metaphor. The kettle is my purchase.")


def test_comparison_expires_on_a_pivot_or_without_a_frame():
    current = "In our metaphor, the soup is boiling over. What would you do first?"
    assert play_task(current, [START, current]) == "my grant application"
    assert not comparison_answer(ASK, ["I need to go out.", START]).guidance
    assert not comparison_answer("Which task is that?", ["The soup is hot."]).guidance
    assert comparison_answer("What does the soup stand for?", [START]).reply == (
        "Your grant application."
    )
    assert not comparison_answer("In our metaphor, what does the clock stand for?", [START]).reply


def test_a_mapping_is_neither_a_literal_source_nor_an_adopted_term():
    note = message(3, "user", "In this metaphor, let's always call small experiments lab mode.")
    assert not admit_shorthand(candidate(note, note), [note], session_key="s", owner="u")
    text = "In this metaphor, the kettle is my tax return. My deadline is Friday."
    row = message(1, "user", text)

    def check(quote):
        proposed = {"content": quote, "kind": "fact",
                    "evidence": [{"message_id": 1, "quote": quote}]}
        return admit_source_note(proposed, [row], session_key="s", writer="extractor")[1]

    assert not check("the kettle is my tax return").accepted
    assert check("My deadline is Friday.").accepted


def _admit(text, quote, context, *, split=True):
    source = message(9, "user", text)
    note = {"content": quote, "kind": "fact", "evidence": [{"message_id": 9, "quote": quote}]}
    return admit_source_note(
        note, [source] if split else [*context, source],
        context_rows=context if split else (), session_key="s", writer="extractor",
    )[1]


@pytest.mark.parametrize("split", [True, False])
@pytest.mark.parametrize("quote", [
    "Actually, the soup is my tax return. The kettle is my grant application.",
    "the soup is my tax return", "my grant application",
])
def test_remapping_inherits_only_the_recent_frame(split, quote):
    text = "Actually, the soup is my tax return. The kettle is my grant application."
    result = _admit(text, quote, [message(1, "user", START)], split=split)
    assert not result.accepted
    assert result.metadata["claim_fidelity_refusal"] == "temporary_comparison"


def test_independent_statement_survives_unmarked_comparison():
    context = [message(1, "user", "In this analogy, the lighthouse represents my exam.")]
    text = "Actually, the lighthouse represents my portfolio. My portfolio is due Friday."
    assert not _admit(text, "the lighthouse represents my portfolio", context).accepted
    assert _admit(text, "My portfolio is due Friday.", context).accepted
    literal = "The lighthouse is my favorite building."
    assert _admit(literal, literal, context).accepted


def test_no_projection_across_pivots_other_sessions_speakers_or_future_turns():
    origin = message(1, "user", START)
    elsewhere = message(1, "user", START)
    elsewhere.session_id = "elsewhere"
    text = "The soup is my tax return."
    for history in ([elsewhere], [message(10, "user", START)], [message(1, "assistant", START)],
                    [origin, message(2, "user", "Anyway, let's talk about the pantry.")]):
        assert _admit(text, text, history).accepted
    literal = "Drop the metaphor. The kettle is my favorite purchase."
    assert _admit(literal, "The kettle is my favorite purchase.", [origin]).accepted
