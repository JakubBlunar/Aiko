"""An account that names a person is not a licence to choose among namesakes."""
from contextlib import closing
from types import SimpleNamespace

import pytest

from app.core.conversation.namesake import NEWS, check_name
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_source_note
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.namesake_replay import cases


def test_recall_uses_the_description_in_the_actual_update_only(tmp_path):
    db = ChatDatabase(tmp_path / "roles.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for i, (case, question) in enumerate(cases()):
            owner = f"author{i}"
            key = owner + ":later"
            history = [SimpleNamespace(role=r, content=t) for r, t in case.history]
            assert check_name(case.message, history, db, owner, key, None).guidance == NEWS
            assert not check_name(case.message, history[:2], db, owner, key, None).guidance
            rows = [(6, role, content) for role, content in case.history]
            seed_rows(db, owner, rows + [(7, "user", case.message)])
            recalled = check_name(question, [], db, owner, key, None)
            if case.expected == "open":
                assert "can't tell" in recalled.reply
            else:
                assert case.message in recalled.reply
            assert not check_name(question, [], db, owner, key + ":noremember", None).reply
            assert not check_name(question, [], db, "other", key, None).reply
            db.execute_commit("DELETE FROM messages WHERE content=?", (case.message,))
            assert not check_name(question, [], db, owner, key, None).reply


def test_stated_news_recovers_only_a_literal_update_about_a_shared_name():
    from app.core.memory.name_scope import stated_news

    lines = ["My cousin Mia bought a bike.", "My aunt Mia won a boat.", "Mia got the keys!"]
    rows = [SimpleNamespace(id=n, content=line, role="user", session_id="s")
            for n, line in enumerate(lines, 1)]
    note = dict(kind="event", content="Robin's aunt got the boat keys.", basis="stated",
                temporal_type="past_event", evidence=[dict(message_id=3, quote=lines[2])])
    assert stated_news(note, rows, "s", "Robin")["content"] == 'Robin said, “Mia got the keys!”'
    assert stated_news(note, rows[1:], "s", "Robin") is note
    assert stated_news(note, rows, "other", "Robin") is note
    note["evidence"][0]["quote"] = "Mia"
    assert stated_news(note, rows, "s", "Robin") is note


@pytest.mark.parametrize("role", ["", "My neighbour "])
@pytest.mark.parametrize("writer", ["inline", "extractor"])
def test_a_shared_name_does_not_transfer_another_persons_role(role, writer):
    news = role + "Cal received a letter!"
    lines = ["My colleague Cal is waiting for a parcel.",
             "My neighbour Cal ordered a book.", news]
    rows = [SimpleNamespace(id=n, content=line, role="user", session_id="s",
                            created_at="2026-10-01T12:00:00+00:00")
            for n, line in enumerate(lines, 1)]
    candidate = {"content": "Mira's colleague Cal received a letter about a parcel.",
                 "kind": "event" if writer == "extractor" else "self_tagged",
                 "temporal_type": "past_event", "basis": "reported",
                 "evidence": [{"message_id": 3, "quote": news}]}
    note, outcome = admit_source_note(candidate, rows[2:], session_key="s", writer=writer,
                                      context_rows=rows[:2], user_name="Mira")
    assert outcome.accepted and note["content"] == f'Mira said, “{news}”'
    assert outcome.metadata["admission"]["source_message_ids"] == [3]
    candidate["evidence"].insert(0, {"message_id": 1, "quote": lines[0]})
    note, outcome = admit_source_note(candidate, rows, session_key="s", writer=writer,
                                      user_name="Mira")
    assert outcome.accepted and note["content"] == f'Mira said, “{news}”'
    assert outcome.metadata["admission"]["source_message_ids"] == [3]
