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
