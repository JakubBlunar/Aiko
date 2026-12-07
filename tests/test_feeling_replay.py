from contextlib import closing
import json

import pytest

from app.core.infra.chat_database import ChatDatabase
from scripts.feeling_cases import PRIVATE, READ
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
