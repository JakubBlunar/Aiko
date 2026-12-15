from contextlib import closing

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.touch.gesture_preferences import _READ, blocks_action, waiting_kinds


@pytest.mark.parametrize(("text", "expected"), [
    ("Please don't offer me hugs anymore. I'll ask when I want one.", {"hug"}),
    ("No high fives unless I ask.", {"high_five"}),
    ("Head pats only when I ask.", {"head_pat"}),
    ("Please only poke me if I ask.", {"poke"}),
    ("Please wait for me to ask before you pat my head.", {"head_pat"}),
    ("Please don't hug me only when I ask.", set()),
    ("I'd love it if Tess hugged me again.", set()),
    ("I don't want to hug you anymore.", set()),
    ('The line is "No hugs unless I ask." What do you think?', set()),
    ("Don't hug me anymore when my shoulder hurts.", set()),
])
def test_standing_scope_and_direction(tmp_path, text, expected):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        db.add_message("robin:old", "user", text)
        assert waiting_kinds(db, "robin:new", "Hello") == expected


def test_current_limits_only_veto_matching_gestures_for_this_turn(tmp_path):
    from app.core.touch.gesture_preferences import declines_example

    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        for line in ("Good night. I'm too tired for hugs.", "Not up for a hug.",
                     "I don't feel like a hug tonight."):
            assert waiting_kinds(db, "robin:s", line) == {"hug"}
            assert declines_example(line, "I love it when you hug me.")
            assert not declines_example(line, "I like the farewell wave.")
            db.add_message("robin:s", "user", line)
        assert not waiting_kinds(db, "robin:s", "I'm back.")
        assert not waiting_kinds(db, "robin:s", 'Lea said "Not up for hugs."')
        assert not waiting_kinds(db, "robin:s", "Not up for hugs. Actually, hug me.")


def test_retained_sources_survive_restart_and_follow_edits(tmp_path):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        source = db.add_message("robin:old", "user", "Hugs only when I ask. No boops unless I ask.")
        db.add_message("robin:old", "assistant", "You can hug me again.")
        db.add_message("robin:one:noremember", "user", "Hugs are welcome again.")
        db.add_message("robin:old", "user", "Can I have one hug now?")
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        def current(text="Hello"):
            return waiting_kinds(db, "robin:next", text)

        assert current() == {"hug", "boop"}
        assert current("Could I have a hug?") == {"boop"}
        assert current("Could you give me a hug?") == {"boop"}
        assert current("You can hug me again.") == {"boop"}
        db.add_message("robin:next", "user", "You can hug me again.")
        assert current() == {"hug", "boop"}
        assert not waiting_kinds(db, "robin_2:next", "Hello")
        clear = db.add_message("robin:next", "user", "You can offer me hugs again.")
        assert current() == {"boop"}
        db.update_message_content(clear, "I was quoting someone else.")
        assert current() == {"hug", "boop"}
        db.delete_message_rows("robin:old", [source])
        assert not current()
        plan = db.execute_fetchall("EXPLAIN QUERY PLAN " + _READ, ("robin", 0))
        assert any("SEARCH messages USING INDEX idx_messages_gesture_preferences" in r[-1]
                   for r in plan)


@pytest.mark.parametrize("offer,answer,allowed", [
    ("Want a hug?", "Yes, please!", True),
    ("I hear you. Would you like a hug?", "I'd like that.", True),
    ("Hug?", "Sure.", True),
    ("Want a hug or a head pat?", "Yes please.", False),
    ("Tea? Want a hug?", "Yes please.", False),
    ("Want some tea?", "Yes please.", False),
    ('He asked, "Want a hug?"', "Sure.", False),
    ("Want a hug?", "Yes, but not now.", False),
    ("Want a hug?", "Yes? I'm not sure.", False),
    ("Want a hug?", "Thanks!", False),
    ("Want a hug?", "Yes please. Actually, no.", False),
])
def test_short_answer_only_opens_one_offer_once(tmp_path, offer, answer, allowed):
    db = ChatDatabase(tmp_path / "reply.db")
    with closing(db._get_conn()):
        db.add_message("r:old", "user", "No hugs unless I ask. No head pats unless I ask.")
        expected = {"head_pat"} if allowed else {"head_pat", "hug"}
        assert waiting_kinds(db, "r:now", answer, offer) == expected
        db.add_message("r:now", "user", answer)
        assert waiting_kinds(db, "r:next", "Hello") == {"head_pat", "hug"}


@pytest.mark.parametrize("words", ["No.", "No, thank you.", "No thanks. High five?",
                                   "Maybe later.", "I'd rather not.", "Not right now."])
def test_decline_is_scoped_to_offered_gesture(tmp_path, words):
    db = ChatDatabase(tmp_path / "decline.db")
    with closing(db._get_conn()):
        assert waiting_kinds(db, "r:now", words, "How about a head pat?") == {"head_pat"}
        assert not waiting_kinds(db, "r:now", words, "Want some tea?")
        assert not waiting_kinds(db, "r:now", words)


@pytest.mark.parametrize("kind,label,blocked", [
    ("wrap", "arms around shoulders, holding gently", True),
    ("act", "wraps arms around Robin's shoulders", True),
    ("act", "slips one arm gently around your waist", True),
    ("act", "pulls you in close", True),
    ("act", "holds you in my arms", True),
    ("act", "wraps arms around herself", False),
    ("act", "wraps arms around a pillow", False),
    ("act", "pulls blanket around your shoulders", False),
    ("act", "folds arms", False),
    ("wave", "waves from across the room", False),
])
def test_free_text_also_respects_the_requested_action(kind, label, blocked):
    assert blocks_action({"hug"}, kind, label) is blocked
    assert not blocks_action({"head_pat"}, kind, label)


def test_hair_pat_is_still_a_head_pat():
    assert blocks_action({"head_pat"}, "act", "pats your hair gently")
    assert not blocks_action({"head_pat"}, "act", "pats the chair beside me")


def test_not_now_and_custom_gesture(tmp_path):
    db = ChatDatabase(tmp_path / "temp.db")
    with closing(db._get_conn()):
        assert waiting_kinds(db, "robin:here", "Not right now.", "Want a hug?") == {"hug"}
        assert not waiting_kinds(db, "robin:here", "Not now.", "Want some tea?")
        assert waiting_kinds(db, "robin:here", "No head pats, please.") == {"head_pat"}
        db.add_message("robin:here", "user", "No hugs right now.")
        assert waiting_kinds(db, "robin:here", "No hugs right now.") == {"hug"}
        assert not waiting_kinds(db, "robin:next", "Hello")
        assert blocks_action({"hug"}, "bear_hug", "")
        assert blocks_action({"hug"}, "cozy", "hugged you")
        assert not blocks_action({"hug"}, "high_five", "gave you a high five")


@pytest.mark.parametrize(("prior", "words", "tag", "during", "expected"), [
    ("No hugs unless I ask.", "I'm nervous.", "hug", "", []),
    ("No hugs unless I ask.", "Hug?", "hug", "", ["hug"]),
    ("No hugs unless I ask.", "I could use a little company.", "bear_hug", "", []),
    ("No hugs unless I ask.", "High five?", "high_five", "", ["high_five"]),
    ("No hugs right now.", "I'm nervous.", "hug", "", ["hug"]),
    ("No hugs unless I ask.", "Hugs are welcome again.", "hug", "", ["hug"]),
    ("", "Hello", "hug", "Please don't offer me hugs anymore.", []),
    ("No hugs unless I ask.", "I'm nervous.", "act::wrap arms around your shoulders", "", []),
])
def test_normal_dispatch_uses_current_and_midstream_requests(tmp_path, prior, words, tag, during,
                                                            expected):
    from app.core.session.prompt_assembler import PromptAssembler
    from tests.test_turn_runner_mood_fallback import _build_runner

    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        if prior:
            db.add_message("robin:yesterday", "user", prior)
        runner = _build_runner(stream_tokens=[])
        runner._db = db
        runner._prompt = PromptAssembler(db, continuity_max_messages=0)

        def stream(*args, **kwargs):
            yield "I'm here. "
            if during:
                db.add_message("robin:another-window", "user", during)
            yield f"[[touch:{tag}]]"

        runner._ollama.chat_stream.side_effect = stream
        events = []
        result = runner.run(session_key="robin:today", user_text=words,
                            on_touch=lambda kind, *_: events.append(kind))
        assert result.assistant_message_id and not result.aborted
        assert events == expected
