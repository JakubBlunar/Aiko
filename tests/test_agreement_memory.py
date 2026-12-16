from contextlib import closing

import pytest

from app.core.conversation.exchange_recall import decision_request, lookup_exchange
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.request_wording import prepare_exchanges, signal_exchange
from app.llm.token_utils import estimate_tokens

KEY = "fiction:old"
REQUEST = "Please warn me before recording so I can put away my notes."
OFFER = "How about I flash the lamp twice first?"
ACCEPT = "Yes, two flashes first. That works for me."
CHANGE = "Could you wave instead of flashing the lamp?"
ASK = "What did we agree about recording and why?"


@pytest.mark.parametrize(("response", "state"), [
    (ACCEPT, "accepted"), (CHANGE, "alternative"), ("I found my pen.", "open"),
    ("Yes, dinner works for me.", "open"), ("Yes, but only if I wave.", "open"),
])
def test_user_receipts_and_original_exchange(tmp_path, response, state):
    db = ChatDatabase(tmp_path / "chat.db")
    assert signal_exchange(REQUEST, OFFER, response) == state
    with closing(db._get_conn()):
        messages = [("user", REQUEST), ("assistant", OFFER), ("user", response)]
        rows = [db.get_message_row(db.add_message(KEY, role, text)) for role, text in messages]
        candidate = dict(kind="preference", basis="reported", content="Robin wants a warning.",
                         evidence=[dict(message_id=rows[0].id, quote=REQUEST)])
        prepared, = prepare_exchanges([candidate], rows, KEY, "Robin")
        result = lookup_exchange(db, ASK, "fiction:new", "Robin", budget=450,
                                 estimate_tokens=estimate_tokens)
        assert REQUEST in result.reply and OFFER in result.reply
        if state == "open":
            assert prepared == candidate and response not in result.reply
            assert "can't confirm" in result.reply
            return
        assert response in result.reply
        assert OFFER not in prepared["content"] and response in prepared["content"]
        assert ("proposed an alternative" in prepared["content"]) == (state == "alternative")
        assert ("accepted the suggestion" in prepared["content"]) == (state == "accepted")
        _, admission = admit_source_note(prepared, rows, session_key=KEY, writer="extractor",
                                         user_name="Robin")
        assert admission.accepted, admission.metadata
        assert admission.metadata["admission"]["source_message_ids"] == [rows[0].id, rows[2].id]
        for opt in (dict(destination="working"), dict(basis="inferred"),
                    dict(evidence=[dict(message_id=rows[1].id, quote=OFFER)])):
            note = {**candidate, **opt}
            assert prepare_exchanges([note], rows, KEY, "Robin") == [note]


def test_question_with_second_action_does_not_take_a_recall_shortcut():
    assert not decision_request("What did we agree about recording and book a room and why?")
    assert not signal_exchange(REQUEST, "How about I [[remember:that]]?", ACCEPT)


def test_acknowledgment_can_locate_but_never_supply_user_testimony(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        reply = "Sure, I can wave instead."
        rows = [db.get_message_row(db.add_message(KEY, role, content)) for role, content in (
            ("user", REQUEST), ("assistant", OFFER), ("user", CHANGE), ("assistant", reply))]
        candidate = dict(kind="preference", basis="reported", content="Robin wants waving.",
                         evidence=[dict(message_id=rows[-1].id, quote=reply)])
        note, = prepare_exchanges([candidate], rows, KEY, "Robin")
        assert [s["message_id"] for s in note["evidence"]] == [rows[0].id, rows[2].id]
        assert reply not in note["content"] and CHANGE in note["content"]
        assert prepare_exchanges([candidate], rows[1:], KEY, "Robin") == [candidate]
        assert prepare_exchanges([candidate], rows, "other", "Robin") == [candidate]
        assert prepare_exchanges([candidate], rows[:-1], KEY, "Robin") == [candidate]


def test_quoted_acknowledgment_does_not_replace_or_invalidate_full_user_response(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        reply = 'Got it. I will say "ready" first.'
        rows = [db.get_message_row(db.add_message(KEY, role, content)) for role, content in (
            ("user", REQUEST), ("assistant", "I could say ready before recording."),
            ("user", "Yes, say ready first. That works for me."), ("assistant", reply))]
        claim = dict(kind="preference", basis="reported", content="Aiko promised a warning.",
                     evidence=[dict(message_id=rows[2].id, quote=rows[2].content),
                               dict(message_id=rows[3].id, quote="I will say 'ready' first.")])
        note, = prepare_exchanges([claim], rows, KEY, "Robin")
        assert [s["message_id"] for s in note["evidence"]] == [rows[0].id, rows[2].id]
        assert "promised" not in note["content"] and rows[2].content in note["content"]
        claim["evidence"][1]["quote"] = "Something else."
        assert prepare_exchanges([claim], rows, KEY, "Robin") == [claim]


@pytest.mark.parametrize(("response", "expected"), [
    ("I enjoyed them.", "not sure"), ("Yes, let's continue.", "You agreed"),
    ("Only for one more concert.", "one more concert"),
])
def test_trial_and_later_offer_are_one_exchange(tmp_path, response, expected):
    db = ChatDatabase(tmp_path / "chat.db")
    question = "Did we decide to keep taking intermissions?"

    def read(budget=450):
        return lookup_exchange(db, question, "fiction:new", "Robin", budget=budget,
                               estimate_tokens=estimate_tokens)

    with closing(db._get_conn()):
        lines = (("assistant", "How about intermissions?"),
                 ("user", "We tried intermissions together."),
                 ("assistant", "Shall we keep taking intermissions?"),
                 ("user", response))
        ids = [db.add_message(KEY, role, text) for role, text in lines]
        result = read()
        assert result.message_ids == ids and expected in result.reply
        assert lines[2][1] in result.reply and lines[3][1] in result.text
        assert expected not in read(5).reply
        db.add_message(KEY, "assistant", "I see.")
        db.add_message(KEY, "user", "Actually, no. I've changed my mind.")
        assert expected not in read().reply
