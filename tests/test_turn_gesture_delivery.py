"""A gesture is an action attached to a completed assistant turn."""
import pytest

from tests.test_turn_runner_mood_fallback import _build_runner


@pytest.mark.parametrize("voice", [True, False])
@pytest.mark.parametrize("tag,kind,label", [
    ("[[touch:wave]]", "wave", "waved at you"),
    ("[[touch:pressed a finger to her lips]]", "act", "pressed a finger to her lips"),
    ("[[reaction:happy]]\n[[touch:curtsy::dipped into an elaborate curtsy]]",
     "curtsy", "dipped into an elaborate curtsy"),
])
def test_silent_gesture_has_a_real_badge_and_no_speech(tmp_path, voice, tag, kind, label):
    from contextlib import closing
    import json

    from app.core.infra.chat_database import ChatDatabase
    from app.core.session.avatar_mixin import AvatarMixin
    from app.core.touch.touch_gestures import TouchService

    db = ChatDatabase(tmp_path / "quiet.db")
    session = "robin:gesture"
    host = AvatarMixin()
    host._touch_service = TouchService(chat_db=db)
    host._current_turn_gestures = []
    events, speech, visible = [], [], []
    host._avatar_touch_listeners = [events.append]
    runner = _build_runner(stream_tokens=[tag[:5], tag[5:-2], tag[-2:]])
    runner._db = db
    with closing(db._get_conn()):
        db.add_message(session, "assistant", "Before")
        result = runner.run(
            session_key=session, user_text="Your turn.", on_token=visible.append,
            on_tts_chunk=(lambda text, mood: speech.append(text)) if voice else None,
            on_touch=lambda *args: host._emit_avatar_touch(*args, chat_session=session),
        )
        assert result.outcome.status == "gesture_only"
        assert not result.outcome.learning_eligible
        assert not (speech or visible or result.text)
        assert [e["session"] for e in events] == [session]
    reopened = ChatDatabase(tmp_path / "quiet.db")
    with closing(reopened._get_conn()):
        row = reopened.get_message_row(result.assistant_message_id)
        badge, = json.loads(row.gestures)
        assert (badge["kind"], badge["label"]) == (kind, label)
        assert row.content == ""
        assert reopened.get_turn_outcomes(session)[-1]["assistant_message_id"] == row.id


def test_empty_unfinished_correction_gets_one_fresh_reply_without_replaying_hidden_text():
    runner = _build_runner(stream_tokens=[])
    runner._ollama.chat_stream.side_effect = [
        iter(["[[correct]]discard this [[touch:hug]]"]), iter(["Understood. [[touch:hug]]"]),
    ]
    events, visible = [], []
    result = runner.run(session_key="test:quiet", user_text="Please stop.", on_token=visible.append,
                        on_touch=lambda *args: events.append(args))
    assert runner._ollama.chat_stream.call_count == 2
    assert "discard this" not in str(runner._ollama.chat_stream.call_args_list[-1])
    assert not events and "".join(visible) == result.text == "Understood."


@pytest.mark.parametrize("text,reason", [
    ("[[correct]]unfinished", "length"), ("[[correct]]unfinished", "cancelled"),
    ("Keep this. [[correct]]unfinished", "stop"),
    ("[[correct]]old[[/correct]]new", "stop"),
])
def test_word_retry_leaves_truncation_cancellation_and_visible_corrections_alone(text, reason):
    runner = _build_runner(stream_tokens=[text])
    runner._ollama.last_usage.done_reason = reason
    runner.run(session_key="test:quiet", user_text="Please stop.")
    assert runner._ollama.chat_stream.call_count == 1


@pytest.mark.parametrize("text", ["Please give me physical space.", "Ready?"])
def test_suppressed_gesture_can_recover_in_words_once(text):
    runner = _build_runner(stream_tokens=[])
    runner._ollama.chat_stream.side_effect = [
        iter(["[[touch:wave]]"]), iter(["I'm here. [[touch:hug]]"]),
    ]
    events = []
    result = runner.run(session_key="test:quiet", user_text=text,
                        on_touch=lambda *args: events.append(args))
    assert len(events) == int(text == "Ready?")
    assert result.outcome.status == "completed"
    assert result.text == "I'm here."
    assert runner._ollama.chat_stream.call_count == 2


@pytest.mark.parametrize("tag,reason", [
    ("[[touch:wave]]", "length"), ("[[touch:wave]]", "cancelled"),
    ("[[touch:wave]]", "content_filter"), ("[[touch:wave", "stop"),
    ("[[touch:wave]][[touch:poke]]", "stop"),
    ("[[touch:wave]][[remember:made something up]]", "stop"),
])
def test_no_silent_success_on_incomplete_or_mixed_controls(tag, reason):
    runner = _build_runner(stream_tokens=[tag])
    runner._ollama.last_usage.done_reason = reason
    events = []
    result = runner.run(session_key="test:quiet", user_text="Ready?",
                        on_touch=lambda *args: events.append(args))
    assert not events
    assert result.outcome.status != "gesture_only"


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
    (["Of course. [[high_five]] Take your time."], "stop"),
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
