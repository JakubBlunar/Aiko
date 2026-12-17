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
    "Why was the library originally closed?",
    "Can you guess why I originally took the train?",
])
def test_unrelated_questions_keep_normal_reply(line):
    original = [dict(role="user", content=line)]
    assert with_recall_scope(original, line) is original


def test_original_motive_guidance_after_lookup_keeps_source_intact():
    question = "What was my original reason for changing workshops?"
    messages = [dict(role="user", content=question),
                dict(role="assistant", tool_calls=[{"name": "recall"}]),
                dict(role="tool", name="recall", content="{}")]
    result = with_recall_scope(messages, question)
    assert "different choice" in result[0]["content"]
    assert result[1:] == messages[1:] and messages[0]["content"] == question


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


@pytest.mark.parametrize("tool", ["recall", "conversation_history"])
def test_missing_day_is_not_a_denial_or_the_message_date(tool):
    q = "Did I mention which day my rehearsal was? What happened?"
    query = dict(role="user", content=q)
    calls = dict(role="assistant", tool_calls=[{"name": tool}])
    for result in ('{"error":"unavailable"}', '{"hits":[]}'):
        messages = [query, calls, dict(role="tool", name=tool, content=result)]
        updated = with_recall_scope(messages, q)
        assert "day or what happened" in updated[0]["content"]
        assert updated[1:] == messages[1:] and query["content"] == q
    prior = dict(role="user", content="At my rehearsal I tried a new bow.")
    guidance = with_recall_scope([prior, query], q)[1]["content"]
    assert "Ignore message dates" in guidance and "explicit denial" in guidance
    assert "don't remember which day" in guidance


@pytest.mark.parametrize(("subject", "label", "visible", "expected"), [
    ("user", "Once tried gliding.", True, True),
    ("relationship", "We discussed gliding.", True, True),
    ("user", "Once tried gliding.", False, False),
    ("user", "Once tried sailing.", True, False),
    ("aiko", "Once tried gliding.", True, False),
])
def test_optional_callback_only_for_a_visible_personal_match(subject, label, visible, expected):
    line = "I finally went gliding again!"
    trace = {"surfaced": [{"subject": subject, "label": label}]}
    system = dict(role="system", content=label if visible else "No context")
    messages = [system, dict(role="user", content=line)]
    result = with_recall_scope(messages, line, concepts=trace)
    assert (result is not messages) == expected
    assert result[0] is system and messages[1]["content"] == line
    if expected:
        assert "only if it adds" in result[1]["content"]


@pytest.mark.parametrize("line", [
    "I made four bowls! Add the other two, just the total!",
    "I made four bowls! How many have I made?",
    "Translate 'I made bowls!'",
    "I've been thinking about my progress. What stands out on this map?",
])
def test_background_impression_leaves_direct_tasks_alone(line):
    label = "A pair of bowls cracked."
    messages = [dict(role="system", content=label), dict(role="user", content=line)]
    trace = {"surfaced": [{"subject": "user", "label": label}]}
    assert with_recall_scope(messages, line, concepts=trace) is messages


def test_reflection_can_use_other_sources_without_a_matching_concept():
    line = "What do you remember about my progress with weaving?"
    messages = [dict(role="user", content=line), dict(role="tool", name="recall", content="{}")]
    scoped = with_recall_scope(messages, line, concepts={"surfaced": []})
    assert "actual earlier account" in scoped[0]["content"] and scoped[1] is messages[1]
    label = "Learned weaving with neighbours."
    trace = {"surfaced": [{"subject": "user", "label": label}]}
    scoped = with_recall_scope([dict(role="system", content=label), *messages],
                               line, concepts=trace)
    assert "paraphrase" in scoped[1]["content"]


@pytest.mark.parametrize("line", [
    "Did we agree to keep swapping books or did we just try it?",
    "What did we decide about game night?",
    "Did we say we'd use the shared list again?",
])
def test_trial_scope_survives_history_and_notes_without_modifying_them(line):
    from app.core.conversation.personal_account import choice_recall_prompt

    original = [dict(role="user", content=line)]
    assert choice_recall_prompt(original, line) is original
    for suffix in ([], [dict(role="tool", name="recall", content="{}")],
                   [dict(role="tool", name="conversation_history", content="{}")]):
        request = original + suffix
        answer = with_recall_scope(request, line)
        assert "don't remember" in answer[0]["content"]
        assert original[0]["content"] == line and answer[1:] == suffix


@pytest.mark.parametrize("line", [
    "Should we keep using shorter rounds?", "Let's do that again!",
    "Did we agree to keep playing? Can you start it?",
])
def test_new_decision_is_not_a_recollection(line):
    messages = [dict(role="user", content=line)]
    assert with_recall_scope(messages, line) is messages


def test_retrieval_encourages_partial_recall_but_never_supplies_assent():
    line = "What did we decide about our walks?"
    messages = [dict(role="user", content=line)]
    for recalled in (True, False):
        answer = with_recall_scope(messages, line, recalled=recalled)[0]["content"]
        assert "explicit acceptance" in answer
        assert ("start with" in answer) == recalled


def test_general_stance_and_one_action_leave_reasons_open():
    for line in ("How do I generally feel about crowds? What did I agree to do?",
                 "How do I usually feel about concerts?"):
        messages = [dict(role="user", content=line)]
        for recalled in (True, False):
            result = with_recall_scope(messages, line, recalled=recalled)
            assert "general stance" in result[-1]["content"]
            assert messages[-1]["content"] == line
    line = "How do you generally feel about concerts?"
    messages = [dict(role="user", content=line)]
    assert with_recall_scope(messages, line) is messages


def test_identifier_scope_preserves_siblings_and_fallback():
    q = "Which box had my blue pencils? Just the code, or UNKNOWN."
    header = "- [subject=user; source=observation; domain=conversation] "
    other = header + "My red pencils were in box PEN-761."
    right = header + "My blue pencils were in box ART-472."

    def scope(block, line=q, prior=()):
        messages = [dict(role="system", content=block), *prior, dict(role="user", content=line)]
        return with_recall_scope(messages, line)[-1]["content"]

    for pair in ((right, other), (other, right)):
        assert "blue, box, pencils" in scope("\n".join(pair))
    assert "Please say UNKNOWN" in scope(other)
    assert "Please say UNSURE" in scope(other, q.replace("UNKNOWN", "UNSURE"))
    assert scope(other + "\nThe document says ART-472.") == q
    assert scope(other, prior=[dict(role="user", content=right)]) == q
    assert scope(other, "Where are the pencils?") == "Where are the pencils?"
    negated = q.replace("or UNKNOWN", "don't say UNKNOWN")
    assert scope(other, negated) == negated
    alternate = q.replace("or UNKNOWN", "or 'no idea'")
    assert "requested fallback" in scope(other.replace("PEN-", "PEN/"), alternate)
    assert "UNKNOWN" not in scope(other, alternate)


def test_earlier_favourite_and_trying_an_alternative():
    for q in ("What was my favorite part at first? Has it changed?",
              "Which of the tunes did I like best originally?"):
        messages = [dict(role="user", content=q)]
        for recalled in (True, False):
            assert "Trying an option" in with_recall_scope(
                messages, q, recalled=recalled)[-1]["content"]
    q = "I tried my favorite tea again."
    messages = [dict(role="user", content=q)]
    assert with_recall_scope(messages, q) is messages


def test_connection_can_stay_private_and_does_not_change_transcript():
    news = "I picked up some new drawing supplies."
    context = "- Possible personal connection. Aiko (you) said a week ago, “I like sketching.”"
    messages = [dict(role="system", content=context), dict(role="user", content=news)]
    result = with_recall_scope(messages, news)
    assert result[0] == messages[0] and messages[-1]["content"] == news
    guidance = result[-1]["content"]
    assert "optional" in guidance and "reasons open" in guidance
    assert with_recall_scope(messages[1:], news) == messages[1:]


def test_connection_does_not_override_question_or_commitment_scope():
    marker = "- Possible personal connection."
    question = "What did I say about my wrist? Is that usual for me?"
    messages = [dict(role="system", content=marker), dict(role="user", content=question)]
    assert "frequency" in with_recall_scope(messages, question)[-1]["content"]
    news = "The folding stand is ready!"
    messages = [dict(role="system", content=marker + " Earlier commitment only."),
                dict(role="user", content=news)]
    assert "promise" in with_recall_scope(messages, news)[-1]["content"]
