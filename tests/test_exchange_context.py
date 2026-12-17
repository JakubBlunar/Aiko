"""The adjacent exchange can clarify a reply without changing the saved transcript."""
import pytest

from app.core.conversation.exchange_context import recent_exchange, relationship_scope
from app.core.conversation.recall_question import with_recall_scope
from scripts.everyday_continuity_replay import CASES


def transcript(case):
    (prior, reply), current, _ = CASES[case]
    return [dict(role="user", content=prior), dict(role="assistant", content=reply),
            dict(role="user", content=current)]


@pytest.mark.parametrize("case", ["CN67-laugh", "CN67-resolved", "CN68-you", "CN71-warm"])
def test_scoped_to_adjacent_unmodified_text(case):
    messages = transcript(case)
    original = messages[-1]["content"]
    changed = with_recall_scope(messages, original)
    assert changed[:-1] == messages[:-1]
    assert changed[-1]["content"].startswith(original + "\n\n[")
    assert messages[-1]["content"] == original
    for extra in (dict(images=["x"]), dict(tool_calls=[{}]), dict(role="tool"),
                  dict(content=None)):
        other = [messages[0], {**messages[1], **extra}, messages[-1]]
        assert recent_exchange(other) == ("", "")
        assert with_recall_scope(other, original) is other


def scope(case):
    messages = transcript(case)
    return relationship_scope(messages[-1]["content"], *recent_exchange(messages))


def test_confirmation_is_personal_and_unqualified():
    assert "explicitly confirmed" in scope("CN67-resolved")
    for case in ("CN67-laugh", "CN67-partial"):
        assert "Without confirmation" in scope(case)
    for statement in ("They said we're okay.", "If we're okay.", "We're okay, but it hurts."):
        text = statement + " Did we work things out?"
        assert "explicitly confirmed" not in relationship_scope(text, "Ouch.", "I'm sorry.")
        assert not relationship_scope(text, "Ouch.", "I see.")


def test_disagreement_and_target_are_independent():
    assert "feedback for you" in scope("CN68-you")
    assert "someone else" in scope("CN68-away")
    assert not scope("CN68-open")
    assert "positions" in scope("CN71-warm")
    assert "explicitly" in scope("CN71-agree")
    for text in ("I agree with you. But only about the debate. Did we agree?",
                 "She said I agree with you. I loved debating. Did we agree?"):
        assert "explicitly" not in relationship_scope(text, "Good.", "Maybe.")
    assert not scope("CN71-stop")
