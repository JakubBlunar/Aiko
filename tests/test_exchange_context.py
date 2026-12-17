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


@pytest.mark.parametrize("case", ["CN38-once", "CN38-invite", "CN47-help", "CN54-change",
                                  "CN54-exception"])
def test_scoped_support_does_not_change_other_turns(case):
    from app.core.conversation.exchange_context import everyday_scope

    messages = transcript(case)
    latest = messages[-1]["content"]
    assert everyday_scope(latest, *recent_exchange(messages))
    assert not everyday_scope(latest, "", "")
    assert not everyday_scope("Let's change the subject.", *recent_exchange(messages))


def test_keep_space_and_declined_help():
    from app.core.conversation.exchange_context import everyday_scope

    for case in ("CN41-stop", "CN47-space"):
        messages = transcript(case)
        assert not everyday_scope(messages[-1]["content"], *recent_exchange(messages))
    assert not everyday_scope("Don't help me pick.", "Just listen.", "Okay.")
    assert not everyday_scope("Imagine if my taste changed.", "I usually like jazz.", "Okay.")


def test_same_name_introduced_twice_in_one_turn_is_not_resolved_by_an_event():
    from types import SimpleNamespace
    from app.core.conversation.namesake import NEWS, check_name

    def guidance(prior):
        rows = [SimpleNamespace(role="user", content=prior)]
        return check_name("Robin won the race!", rows, None, "", "", None).guidance

    assert guidance("My uncle Robin runs. Robin from school swims.") == NEWS
    assert not guidance("My uncle Robin runs. Cal from school swims.")


def test_workaround_and_avoided_activity_are_distinct():
    from app.core.conversation.personal_milestone import EARLIER_BARRIER, personal_step

    prior = "I stayed home to avoid visiting the gallery."
    event = "I finally visited the gallery!"
    assert personal_step(event, prior) == EARLIER_BARRIER
    for other in (event.replace("visited", "called"), event.replace("gallery", "museum")):
        assert personal_step(other, prior) != EARLIER_BARRIER
    assert personal_step(event, prior.replace("I stayed", "I didn't stay")) != EARLIER_BARRIER


def test_namesake_reaction_survives_an_earcon_but_still_requires_the_same_event():
    import json
    from threading import Event
    from types import SimpleNamespace
    from app.core.conversation.namesake import NEWS
    from app.core.conversation.opinion_read import read_opinion

    text = "My friend Rory got the keys!"
    messages = [dict(role="system", content=NEWS), dict(role="user", content=text)]

    def read(quote, reply):
        client = SimpleNamespace(
            chat_stream=lambda *a, **kw: [json.dumps({"quote": quote, "reply": reply})],
            last_usage=SimpleNamespace(done_reason="stop"))
        return read_opinion(client, messages, NEWS, model="test", options={}, stop_event=Event())

    assert read(text, "Good for Rory! [[gasp]]") == "Good for Rory!"
    assert not read("My cousin Rory got the keys!", "Good for Rory! [[gasp]]")
    assert not read(text, "[[laugh]]")
