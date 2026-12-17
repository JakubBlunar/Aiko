"""Partial answers settle only the requested detail of the right question."""
from types import SimpleNamespace as NS

import pytest

from app.core.proactive.curiosity_answer import volunteered_answer
from scripts.curiosity_progress_replay import CASES, PLACE, TIME, replay
from scripts.curiosity_followup_replay import CASES as AFTER_ASK, exchange


@pytest.mark.parametrize(("line", "time", "place"), [
    ("Kit's rehearsal starts at noon and is at the theatre.", True, True),
    ("Kit's rehearsal is at 17:20 in the main hall.", True, True),
    ("Kit's rehearsal starts at noon and Lee's rehearsal is in the main hall.", True, False),
    ("Lee's rehearsal is in the main hall at noon.", False, False),
    ("Kit's rehearsal is at noon and the room is unknown.", True, False),
    ("Kit's rehearsal is at noon and the room is unknown?", False, False),
    ("Kit's rehearsal is in the main hall but the time is unknown.", False, True),
    ("Kit's rehearsal is in the morning.", False, False),
    ("Kit's rehearsal is in two hours.", False, False),
    ("Kit's rehearsal isn't at noon or at the theatre.", False, False),
    ("I think Kit's rehearsal is at noon in the theatre.", False, False),
    ("Kit's rehearsal is not at noon.", False, False),
    ("Kit's rehearsal is at noon. I'm not sure though.", False, False),
])
def test_separate_statements_and_qualified_details(line, time, place):
    subject = "Kit's rehearsal"
    verdict = NS(echoed=True, kind="lexical")
    for start, expected in (("When", time), ("Where", place), ("Where and when", time and place)):
        assert volunteered_answer(subject, f"{start} is {subject}?", line, verdict) is expected


@pytest.mark.parametrize(("name", "messages", "expected"), CASES)
def test_multi_turn_progress_survives_reload(tmp_path, name, messages, expected):
    row = replay(tmp_path / "answers.db", messages, lambda _: None)
    assert row.state == ("used" if expected else "pending")
    assert row.ask_count == row.surfaced_count == 0
    evidence = row.payload["answer_parts"]
    assert TIME not in str(evidence) and PLACE not in str(evidence)
    if name == "correction":
        assert evidence["time"]["id"] == 3
    if name in {"time_denied", "place_denied"}:
        assert set(evidence) == ({"place"} if name == "time_denied" else {"time"})
    if expected:
        assert row.used_evidence == "answered/parts"


@pytest.mark.parametrize("change", ["delete", "edit", "speaker", "owner", "session", "question"])
def test_stale_evidence_no_longer_counts(tmp_path, change):
    from contextlib import closing
    from app.core.infra.chat_database import ChatDatabase
    from app.core.proactive.curiosity_progress import current
    from app.core.proactive.cue_store import CueStore

    path = tmp_path / "stale.db"
    row = replay(path, [TIME], lambda _: None)
    db = ChatDatabase(path)
    with closing(db._get_conn()) as conn:
        session = "fiction:chat"
        assert set(current(row, db, session)) == {"time"}
        if change == "delete":
            conn.execute("DELETE FROM messages WHERE id=1")
        elif change == "edit":
            conn.execute("UPDATE messages SET content='Not certain.' WHERE id=1")
        elif change == "speaker":
            conn.execute("UPDATE messages SET role='assistant' WHERE id=1")
        elif change == "question":
            store = CueStore(db, user_id="fiction")
            store.patch_payload(row.id, {"prompt_text": "When and where is my trip?"})
            row = store.get(row.id)
        else:
            session = "else:chat" if change == "owner" else "fiction:else"
        assert not current(row, db, session)


@pytest.mark.parametrize("expired", [True, False])
@pytest.mark.parametrize(("first", "remaining"), [(TIME, "Where"), (PLACE, "When")])
def test_both_offers_show_only_the_open_direction(tmp_path, first, remaining, expired):
    from scripts.curiosity_direction_replay import INVITE, preview
    from scripts.curiosity_progress_replay import QUESTION

    block, want = preview(tmp_path / "offers.db", first, INVITE, expired=expired)
    assert want.startswith(remaining) and QUESTION not in want
    assert (not block if expired else want in block and QUESTION not in block)


def test_removing_the_old_message_restores_the_original_direction(tmp_path):
    from scripts.curiosity_direction_replay import INVITE, preview
    from scripts.curiosity_progress_replay import QUESTION

    block, want = preview(tmp_path / "edit.db", TIME, INVITE, edit=True)
    assert QUESTION in want and QUESTION in block


@pytest.mark.parametrize("text", [TIME, PLACE, "Anyway, I just won the recital!"])
def test_answer_turn_or_pivot_never_spends_an_offer(tmp_path, text):
    from scripts.curiosity_direction_replay import preview

    assert preview(tmp_path / "hold.db", TIME, text) == ["", ""]


@pytest.mark.parametrize(("name", "first", "answer", "expected"), AFTER_ASK)
def test_one_verified_follow_up(tmp_path, name, first, answer, expected):
    row = exchange(tmp_path / "follow.db", name, first, answer, lambda _: None)
    assert row.ask_count == 1
    assert row.state == ("used" if expected else "expired")
    if name in {"revised_source", "reopened", "time_denied", "place_denied"}:
        assert row.payload["feedback"][-1]["state"] == "answer_incomplete"


def test_spontaneous_ask_on_first_partial_turn_targets_the_remaining_part(tmp_path):
    from contextlib import closing
    from app.core.infra.chat_database import ChatDatabase
    from scripts.curiosity_direction_replay import Host
    from scripts.curiosity_progress_replay import EVENT, QUESTION

    db = ChatDatabase(tmp_path / "direct.db")
    with closing(db._get_conn()):
        host = Host(db)
        store = host._cue_store
        ident = store.add("curiosity_seed", EVENT, QUESTION)
        user_id = db.add_message(host.session_key, "user", TIME)
        asked = f"Where is {EVENT}?"
        aid = db.add_message(host.session_key, "assistant", asked)
        host._settle_pool_cues(user_text=TIME, assistant_text=asked, user_message_id=user_id,
                               assistant_message_id=aid)
        assert store.get(ident).state == "awaiting"
        assert store.get(ident).payload["asked_text"] == asked
        mid = db.add_message(host.session_key, "user", PLACE)
        host._settle_awaiting_cues(user_text=PLACE, user_message_id=mid)
        assert store.get(ident).state == "used"
