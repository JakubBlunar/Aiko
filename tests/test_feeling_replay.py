from contextlib import closing
import json

import pytest

from app.core.infra.chat_database import ChatDatabase
from scripts.feeling_cases import PRIVATE, READ
from scripts.feeling_change_cases import change_hint, split_packet
from scripts.feeling_replay import KEY, TreatmentPrompt, accepted, frozen_exchange


def test_retry_reads_only_the_original_exchange_and_each_role_reaches_the_reply(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    persona = tmp_path / "persona.txt"
    persona.write_text("You are Aiko.", encoding="utf-8")
    with closing(db._get_conn()):
        for role, line in PRIVATE:
            db.add_message(KEY, role, line)
        mid = db.add_message(KEY, "user", READ)
        rows = frozen_exchange(db, mid)
        prompt = TreatmentPrompt(db, persona_path=persona, continuity_max_messages=0)
        prompt.extra = "An experimental hint."
        messages, _ = prompt.assemble_with_budget(KEY, READ, current_user_message_id=mid,
                                                   context_window=8192, response_budget=192)
        for row in rows:
            assert any(m["role"] == row.role and row.content in m["content"] for m in messages)
        assert messages[0]["content"].endswith(prompt.extra)
        db.add_message(KEY, "assistant", "Text produced after the frozen event.")
        db.add_message("fiction:elsewhere", "user", "A different chat.")
        assert frozen_exchange(db, mid) == rows


def test_abstention_and_rejected_appraisals_remain_distinct():
    note = {"mode": "abstain", "ids": [], "confidence": "high", "intensity": "none",
            "reading": ""}
    ids = {3, 4, 5}
    assert accepted(json.dumps(note), ids) == note
    note.update(mode="hint", intensity="mild", reading="The planned reading is still ahead.")
    for bad in ([3, 4], [1, 4, 5], ["5"], [True, 5]):
        with pytest.raises(ValueError):
            accepted(json.dumps({**note, "ids": bad}), ids)
    assert accepted(json.dumps({**note, "ids": [4, 5]}), ids)["mode"] == "hint"


def test_change_requires_both_speakers_and_the_current_event(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        db.add_message(KEY, "user", "I bought a sketchpad.")
        db.add_message(KEY, "assistant", "I'd like to keep the back page.")
        mid = db.add_message(KEY, "user", "I tore out the back page.")
        rows = frozen_exchange(db, mid)
        note = {"stake": "keep the back page", "update": "tore out the back page",
                "change": "The page she wanted to keep was removed."}
        assert note["change"] in change_hint(json.dumps(note), rows)
        assert change_hint(json.dumps(dict.fromkeys(note, "")), rows) == ""
        for overrides in ({"stake": "bought a sketchpad"}, {"update": "bought a sketchpad"},
                          {"stake": "keep every page"}, {"change": ""}, {"update": 4}):
            with pytest.raises(ValueError):
                change_hint(json.dumps({**note, **overrides}), rows)


def test_lyrics_contrasts_hold_the_handoff_and_departure_constant():
    from scripts.feeling_change_cases import NIGHT

    private, ready, neutral, bye, other_bye = NIGHT
    assert private.latest == ready.latest
    assert private.history[0] == ready.history[0]
    assert private.history[-1] != ready.history[-1]
    assert private.history == neutral.history == bye.history
    assert ready.history == other_bye.history
    assert bye.latest == other_bye.latest


def test_split_packet_keeps_the_entire_latest_message_in_its_own_field():
    history = ["Aiko: Keep the sketch private.", "Robin: I shared it.\nI meant my own sketch."]
    packet = json.loads(split_packet(history, "I enjoy gallery shows."))
    assert packet["new_information_to_evaluate"] == history[-1]
    assert packet["past_conversation"] == history[:-1]
    assert packet["background_tendency_only"] == "I enjoy gallery shows."
