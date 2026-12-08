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
