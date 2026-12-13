"""Source binding and fallback for concise yes/no troubleshooting exchanges."""
from contextlib import closing
import json
from types import SimpleNamespace

import pytest

from app.core.conversation.conversation_situation import ConversationSituationStore
from app.core.conversation.conversation_situation_worker import ConversationSituationWorker
from app.core.conversation.decision_offer import decision_offer
from app.core.infra.chat_database import ChatDatabase
from scripts.decision_observer_replay import exchange
from scripts.diagnostic_return_replay import Host, RecordedObserver


@pytest.mark.parametrize(("arm", "status", "expected"), [
    ("ask", "open", "ask only"), ("known", "yes", "Inspect the roller"),
    ("pending", "pending", "already a check pending"),
    ("irrelevant", "open", "same step"), ("recall", "prior", "look it up once"),
    ("competing", "open", "ask only"),
])
def test_worker_binds_one_check_and_revalidates_its_sources(tmp_path, arm, status, expected):
    host = Host()
    db = host._chat_db = ChatDatabase(tmp_path / "decisions.db")
    store = host._conversation_situation_store = ConversationSituationStore(db)
    with closing(db._get_conn()):
        ids = [db.add_message(host.session_key, role, content)
               for role, content in exchange("press", arm)]
        observer = RecordedObserver()
        observer.payload = dict(operation="replace", summary="Printing problem",
                                evidence_message_ids=ids, check_status=status)
        worker = ConversationSituationWorker(
            client=observer, chat_db=db, store=store, model="fixture",
            world_snapshot_provider=dict, judgment_shadow_enabled=False)
        state = worker.run(host.session_key)
        notes = state.working_set
        assert notes.question.evidence_message_ids == (ids[0],)
        assert notes.next_check.text == "Does a fresh plate also leave streaks?"
        assert notes.next_check.evidence_message_ids == (ids[1],)
        assert notes.decision_check.if_yes == "Inspect the roller"
        assert notes.decision_check.if_no == (
            "Inspect the roller" if arm == "irrelevant" else "Inspect the original plate")
        block = host._render_conversation_situation_block(notes.question.text)
        assert expected in block
        informed = arm in ("known", "recall")
        assert ("independent confirmation" in block) == informed
        assert ("observed clue" in block) == informed
        if arm == "recall":
            assert "it continued): Inspect the roller." in block
            assert "it stopped): Inspect the original plate." in block
            assert "keep both paths conditional" in block
            assert "Answer: yes." not in block
        if arm == "known":
            assert f"Check: {notes.next_check.text} Answer: yes." in block
            assert block.index("User-reported check result") < block.index("Decision:")
        assert bool(host.recall_information_need(notes.question.text)) == (arm == "recall")
        assert db.update_message_content(ids[1], "I meant to ask about another machine.")
        assert store.get(host.session_key) is None


def test_decline_unsupported_status_and_ambiguous_pairs():
    rows = [SimpleNamespace(role=r, content=c, id=i)
            for i, (r, c) in enumerate(exchange("light", "ask"), 1)]
    offer = decision_offer(rows, None)
    for status in ("prior", "yes", "skip", "pending"):
        raw = json.dumps(dict(operation="replace", check_status=status,
                              evidence_message_ids=[1, 2]))
        assert offer.bind(raw) == raw
    for report in ("Correction, I was testing a different light.", "What if it worked?",
                   "New topic. What should we cook?"):
        assert not decision_offer([*rows, SimpleNamespace(
            role="user", content=report, id=3)], None)
    rows[1].content += " " + rows[1].content
    assert decision_offer(rows, None) is None
    assert decision_offer(rows[:1], None) is None


def test_reversed_steps_status_polarity_and_exact_setup():
    from app.core.conversation.conversation_situation_worker import _SYSTEM_PROMPT
    from app.core.conversation.decision_offer import _direction

    rows = [SimpleNamespace(role=r, content=c, id=i) for i, (r, c) in enumerate((
        ("user", "Why does the audio buzz?"),
        ("assistant", "One check: Does it hum offline. If no, Check the link. "
                      "If yes, Check the recording."),
        ("user", "It stopped humming offline."),
    ), 1)]
    offer = decision_offer(rows, None)
    prompt = offer.system_prompt(_SYSTEM_PROMPT)
    assert '"check_status": "yes|no|skip"' in prompt
    assert "Use pragmatic_frame" in prompt and "decision_check" not in prompt
    assert offer.steps == {"no": "Check the link", "yes": "Check the recording"}
    assert _direction(offer.check, rows[-1].content) == "no"
    assert _direction(offer.check, "It stopped humming online.") is None
    assert _direction("Does it drip upside down?", "It stopped dripping upside down.") == "no"
    assert _direction("Does it squeal at low speed?", "It stopped squealing at low speed.") == "no"
    assert _direction("Does it squeal at low speed?", "It stopped squealing at high speed.") is None
    assert _direction("Does it stop squealing?", "It stopped squealing.") is None
    assert _direction(offer.check, "No.") == "no"
    rows[-1].content = "It stopped flickering on another socket."
    rows[1].content = exchange("light", "ask")[1][1]
    offer = decision_offer(rows, None)
    payload = json.dumps(dict(operation="replace", evidence_message_ids=[1, 2, 3],
                              check_status="yes"))
    assert json.loads(offer.bind(payload))["working_set"]["decision_check"]["answer"] == "no"


def test_changed_setup_and_closed_task_do_not_supply_results():
    rows = [SimpleNamespace(role=r, content=c, id=i) for i, (r, c) in enumerate((
        ("user", "Why is the picture dim?"),
        ("assistant", "Is it dim with the same cable? If yes, Check power. "
                      "If no, Check the adapter."),
        ("user", "I tried a different cable. It was dim."),
    ), 1)]
    assert decision_offer(rows, None) is None
    rows[-1].content = "Yes."
    offer = decision_offer(rows, None)
    for extra in (dict(explicit_end=True), dict(operation="clear"),
                  dict(working_set={"constraints": ["keep my settings"]})):
        raw = json.dumps(dict(operation="replace", evidence_message_ids=[1, 2, 3],
                              check_status="yes") | extra)
        assert offer.bind(raw) == raw
