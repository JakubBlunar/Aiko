"""A gesture is an action attached to a completed assistant turn."""
import pytest

from tests.test_turn_runner_mood_fallback import _build_runner


@pytest.mark.parametrize("voice", [False, True])
@pytest.mark.parametrize(("pieces", "reason", "cancel", "expected"), [
    (["I'm here. [[touch:head_", "pat]]"], "stop", False, ["head_pat"]),
    (["[[reaction:warm]] Well done. [[touch:head_pat]] ",
      "You did it. [[touch:high_five]]"], "stop", False, ["head_pat"]),
    (["Tell me more."], "stop", False, []),
    (["I'm here. [[touch:head_"], "length", False, []),
    (["I'm here. [[touch:head_pat]]"], "length", False, []),
    (["I'm here. [[touch:head_pat]]"], "stop", True, []),
])
def test_gesture_on_completed_turn(voice, pieces, reason, cancel, expected):
    runner = _build_runner(stream_tokens=[])
    runner._ollama.last_usage.done_reason = reason

    def stream(*args, **kwargs):
        yield from pieces
        if cancel:
            runner._stop.set()

    runner._ollama.chat_stream.side_effect = stream
    touches, speech, visible = [], [], []
    runner.run(session_key="test:gestures", user_text="Hello", on_token=visible.append,
               on_touch=lambda kind, emoji, label: touches.append(kind),
               on_tts_chunk=(lambda text, mood: speech.append(text)) if voice else None)
    assert touches == expected
    assert "[[touch" not in "".join(visible)
    assert "[[touch" not in "".join(speech)


@pytest.mark.parametrize(("text", "delivered"), [
    ("I passed! Please give me some physical space while I breathe.", False),
    ("I need a little physical space.", False),
    ("Could you give me some physical space for a bit?", False),
    ("Please keep your distance while I catch my breath.", False),
    ("Could you keep your distance from the stove?", True),
    ("Don't touch me right now.", False),
    ("No touching, please.", False),
    ("The sign said 'no touching'. Did you see it?", True),
    ("Tess asked me to give her physical space.", True),
    ("No physical contact was recorded during practice.", True),
    ("Don't touch my drawing while the ink is wet.", True),
    ("Give me physical space. Actually, please hug me.", True),
    ("Please hug me. On second thought, please give me physical space.", False),
    ("Could you give me a hug?", True),
    ("Remy gave us a hug. What did Remy do?", False),
    ("In the play I imagine giving you a hug. Who is hugging whom?", False),
    ("Remy gave me a hug! Could you give me a hug too?", True),
    ("Give me a hug too. Remy hugged Eli. Who was hugging whom?", True),
    ("My aunt gave me a hug. I wanted to tell you about the rest of the day.", True),
])
def test_current_request_controls_delivery_even_if_model_emits_a_tag(text, delivered):
    runner = _build_runner(stream_tokens=["I'm here. [[touch:hug]]"])
    events = []
    runner.run(session_key="test:space", user_text=text,
               on_touch=lambda kind, *_: events.append(kind))
    assert events == (["hug"] if delivered else [])


@pytest.mark.parametrize("voice", [True, False])
@pytest.mark.parametrize(("pieces", "reason"), [
    (["Of course. [[hu", "g:you're right here]]", " Take your time."], "stop"),
    (["Of course. [[high_five:private label]"], "length"),
])
def test_misnamed_gesture_does_not_leak_or_create_a_receipt(voice, pieces, reason):
    runner = _build_runner(stream_tokens=pieces)
    runner._ollama.last_usage.done_reason = reason
    events, speech, visible = [], [], []
    result = runner.run(session_key="test:rehearsal", user_text="Hello", on_token=visible.append,
                        on_touch=lambda kind, *_: events.append(kind),
                        on_tts_chunk=(lambda text, mood: speech.append(text)) if voice else None)
    assert not events
    for output in (result.text, "".join(visible), "".join(speech)):
        assert all(fragment not in output for fragment in ("[[", "right here", "private label"))
    assert "Of course." in result.text
    if reason == "stop":
        assert "Take your time." in result.text


@pytest.mark.parametrize(("role", "gestures", "expected"), [
    ("assistant", '[{"kind":"fist_bump","label":"an arbitrary badge label"}]', "fist bump"),
    ("assistant", '["head_pat"]', "head pat"),
    ("user", '["hug"]', ""),
    ("assistant", '[{"kind":"bad label"}]', ""),
    ("assistant", "broken json", ""),
])
def test_only_delivered_assistant_gestures_ground_the_following_turn(role, gestures, expected):
    from types import SimpleNamespace

    from app.core.touch.conversation_gestures import gesture_context

    previous = SimpleNamespace(role=role, gestures=gestures)
    context = gesture_context("The lights warmed up.", previous)
    assert bool(context) == bool(expected)
    if expected:
        assert expected in context
        assert "arbitrary badge label" not in context


@pytest.mark.parametrize(("description", "giver"), [
    ("I imagine giving you a hug.", "Robin"),
    ("I imagine you giving me a hug.", "you, Aiko"),
    ('Tess wrote "I imagine giving you a hug."', ""),
    ("I imagine giving you a map while Tess gives me a hug.", ""),
])
def test_source_roles_belong_to_the_speaker_of_the_gesture(description, giver):
    from app.core.touch.conversation_gestures import gesture_context

    block = gesture_context(description + " Who is giving the hug to whom?", None, "Robin")
    assert "They asked who did what." in block
    assert (f"Giver: {giver}." in block) if giver else ("Giver:" not in block)
