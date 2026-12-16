from contextlib import closing

import pytest

from app.core.conversation.personal_account import personal_account
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.memory_store import MemoryStore

SESSION = "fiction:choir"
REPORT = "My choir won the winter singing prize."


def test_one_complete_group_report_across_both_writers(tmp_path):
    path = tmp_path / "test.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        for i, writer in enumerate(("inline", "extractor", "extractor")):
            if i != 1:
                mid = db.add_message(SESSION, "user", REPORT)
            row = db.get_message_row(mid)
            candidate = dict(
                content="Mira won the winter singing prize.", basis="reported",
                temporal_type="past_event",
                kind="event" if writer == "extractor" else "self_tagged",
                evidence=[dict(message_id=mid, quote=REPORT)])
            note, decision = admit_source_note(
                candidate, [row], session_key=SESSION, writer=writer, user_name="Mira")
            assert decision.accepted
            assert note["content"] == f'Mira said, “{REPORT}”'
            store.add(note["content"], note["kind"], [1., 0.], source_session=SESSION,
                      source_message_id=mid, temporal_type=note["temporal_type"],
                      metadata=decision.metadata, provenance=decision.provenance)
            assert store.count() == (1 if i < 2 else 2)


@pytest.mark.parametrize(("words", "question", "expected"), [
    (REPORT, "Who won the winter singing prize?", "Your choir did."),
    ("I won the winter singing prize.", "Who won the winter singing prize?", "You did."),
    (REPORT, "Who won the summer singing prize?", None),
    (REPORT, "Who won the winter singing prize and why?", None),
    ("My choir might have won the winter singing prize.",
     "Who won the winter singing prize?", None),
    ("My team earned a travel grant.", "Who earned the travel grant?", "Your team did."),
])
def test_answer_requires_direct_credit(tmp_path, words, question, expected):
    db = ChatDatabase(tmp_path / "test.db")
    with closing(db._get_conn()):
        mid = db.add_message(SESSION, "user", words)
        qid = db.add_message("fiction:later", "user", question)
        result = personal_account(question, [dict(role="user", content=question)],
                                  ((mid, SESSION, words),), db, "fiction:later", qid)
        assert (result.answer if result else None) == expected
