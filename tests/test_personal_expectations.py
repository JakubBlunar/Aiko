from types import SimpleNamespace

import pytest

from app.core.conversation import personal_expectations as pe
from scripts.personal_expectation_replay import CASES, FRESH


@pytest.mark.parametrize(("key", "expected"), [
    ("TG14-choice", ""), ("TG14-pattern", ""), ("TG14-reason", "can't tell why"),
    ("TG14-constraint", 'preferred'), ("TG14-route", 'preferred'), ("TG14-direct", "walk better"),
    ("CN37-options", 'narrowing'), ("CN37-open", "answers short"), ("CN37-stated", ""),
    ("CN37-format", 'narrowing'), ("CN37-length", 'narrowing'), ("CN38-once", 'appreciation'),
    ("CN38-request", "Please do that"), ("CN38-thanks", "appreciation"),
    ("CN38-scope", "Please do that"),
])
def test_reading_selects_only_the_evidence_needed(key, expected):
    _, _, reports, question, _ = next(c for c in CASES + FRESH if c[0] == key)
    rows = [SimpleNamespace(role="assistant" if key.startswith("CN") and i % 2 == 0 else "user",
                            content=words) for i, words in enumerate(reports)]
    result = pe.personal_reading(question, rows)
    if expected:
        assert expected in result.reply
    else:
        assert not result.reply


@pytest.mark.parametrize("line", [
    "What did you learn about the trip?", "Can you tell me how a bicycle works?",
    'Jo asked "Would you say I prefer cycling?"', "Why do I need to restart?",
    "Can you remind me what time the concert starts?", "Do you prefer spring or autumn?",
])
def test_leave_unrelated_questions_alone(line):
    rows = [SimpleNamespace(role="user", content="Thanks!") for _ in range(3)]
    assert not pe.personal_reading(line, rows).guidance


def test_own_question_is_not_the_users_standing_request():
    rows = [SimpleNamespace(role="assistant", content="I could remind you about every meeting."),
            SimpleNamespace(role="user", content="Thanks for reminding me about the meeting.")]
    assert "appreciation" in pe.personal_reading(
        "Did I ask you to remind me about every meeting?", rows).reply
    rows[-1].content = "Please remind me about client calls."
    assert not pe.personal_reading("Did I ask you to buy groceries?", rows).guidance


@pytest.mark.parametrize("line", [
    "I prefer long conversations.", "I read because I like the story.",
    "I went home so that I could read.", 'Jo said "I went home."',
])
def test_do_not_dismiss_explanations_or_other_speakers(line):
    rows = [SimpleNamespace(role="user", content=words)
            for words in ("I went home.", line)]
    assert not pe.personal_reading("Why do I stay home on those nights?", rows).reply


def test_different_topic_and_constraint_cannot_answer_a_named_comparison():
    rows = [SimpleNamespace(role="user", content=words)
            for words in ("I biked to work.", "The subway was closed.")]
    assert not pe.personal_reading("Would you say I like tea more than coffee?", rows).reply
    rows[-1].content = "I like the walk better now."
    assert not pe.personal_reading("Which do I prefer between tea and coffee?", rows).reply


def test_only_a_related_user_hunch_yields_to_an_explicit_distinction():
    line = "I want silence when I write, but I want music when I draw."
    guess = "Robin might prefer silence for creative work."
    assert pe.resolved_hunch(line, "user", guess)
    assert not pe.resolved_hunch(line, "aiko", guess)
    assert not pe.resolved_hunch(line, "user", "Robin might prefer smaller venues.")
    assert not pe.resolved_hunch('Jo said "' + line + '"', "user", guess)
    assert not pe.resolved_hunch("I want music when I draw.", "user", guess)


def test_refinement_drops_the_competing_guess_before_chat_selection_only():
    from tests.test_context_budget import HypothesisLaneTests

    fixture = HypothesisLaneTests()
    guess = "Robin might prefer silence for creative work."
    host = fixture._build([fixture._candidate(11, guess)])

    def region(text):
        return host.build_relevant_context(user_text=text, recent_turns=[], session_key="s1",
                                           budget_tokens=1800).text

    assert guess not in region("I want silence when I write, but I want music when I draw.")
    assert guess in region("What do you think I like when writing?")
