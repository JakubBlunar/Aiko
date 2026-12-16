"""Only an actual question about an earlier personal pattern merits this guidance."""
import pytest

from app.core.conversation.recall_question import with_recall_scope


@pytest.mark.parametrize("line", [
    "What did I say about my wrist? Is that usual for me?",
    "What do you remember about my travel? Do I often go there?",
    "What did I tell you about the card? Is that something I usually do?",
    "What did I mention about the bus? Does this usually happen to me?",
])
@pytest.mark.parametrize("tool", [None, "recall", "conversation_history"])
def test_scoped_question_survives_local_lookup_only(line, tool):
    messages = [dict(role="user", content=line)]
    if tool:
        messages.extend([dict(role="assistant", tool_calls=[{"name": tool}]),
                         dict(role="tool", name=tool, content="{}")])
    result = with_recall_scope(messages, line)
    assert "frequency" in result[0]["content"]
    assert messages[0]["content"] == line
    assert result[1:] == messages[1:]


@pytest.mark.parametrize("line", [
    "Is this normal for me?", "What did I say about my hands?",
    "Do you remember how to do it? Is that typical for them?",
])
def test_unrelated_questions_keep_normal_reply(line):
    original = [dict(role="user", content=line)]
    assert with_recall_scope(original, line) is original


@pytest.mark.parametrize(("line", "expected"), [
    ("What day was the plan? Did it happen?", "outcome"),
    ("Did I say what day my class was? What happened?", "doubt"),
    ("Do you remember the fabric? Do I generally prefer one kind?", "that choice"),
])
def test_followup_interpretation_even_after_a_lookup(line, expected):
    messages = [dict(role="user", content=line), dict(role="tool", name="recall", content="{}")]
    assert expected in with_recall_scope(messages, line)[0]["content"]


def test_no_insert_in_a_different_turn_or_other_tool_flow():
    line = "What did I say about it? Is this typical for me?"
    current = dict(role="user", content=line)
    for messages in ([current, dict(role="tool", name="web_search")],
                     [dict(current, images=["x"])], [dict(current, content="another")]):
        assert with_recall_scope(messages, line) is messages
