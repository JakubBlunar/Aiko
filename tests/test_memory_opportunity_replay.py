"""Replay-only instrumentation also covers paths without a notebook opportunity."""
from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.memory_opportunity_replay import records, trace
from tests.test_turn_outcomes import _runner

NOTE = '[[remember:{"content":"I prefer paper maps.","quote":"I prefer paper maps."}]]'
REPLY = "Understood. " + NOTE
MESSAGE = "I prefer paper maps."


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "replay.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        yield db, store


def scripted(db, store, reply=REPLY):
    runner = _runner(db, reply)
    runner._memory_store = store
    runner._embedder = SimpleNamespace(embed=lambda _: np.array([1., 0., 0.]))
    return runner


@pytest.mark.parametrize("route", ["checked", "quiet", "cancel", "missing", "pass"])
def test_distinguish_no_opportunity_from_no_note(setup, route):
    db, store = setup
    text = {"quiet": "[[touch:wave]]", "pass": "Thanks!"}.get(route, REPLY)
    runner = scripted(db, None if route == "missing" else store, text)
    if route == "checked":
        runner._prompt.assemble_with_budget.return_value[1].decision_reply = "Checked."
    if route == "cancel":
        def interrupt(*args, **kwargs):
            yield text
            runner.request_stop()
        runner._ollama.chat_stream.side_effect = interrupt

    def dispatch(kind, emoji, label):
        gesture = SimpleNamespace(kind=kind, emoji=emoji, label=label)
        return SimpleNamespace(dispatched=True, gesture=gesture)

    with trace(store) as (counts, proposals):
        result = runner.run("s", MESSAGE, on_touch=dispatch)
    assert not proposals and not records(store)
    assert result.outcome.status == {"cancel": "cancelled", "quiet": "gesture_only"}.get(
        route, "completed")
    assert counts["entry"] == int(route in {"missing", "checked", "pass"})
    assert counts["unavailable"] == int(route == "missing")
    assert runner._ollama.chat_stream.called == (route != "checked")
    if route == "checked":
        assert result.text == "Checked."


def test_count_parse_failure_rejection_insert_and_duplicate_separately(setup):
    db, store = setup
    with trace(store) as (counts, proposals):
        for text in (REPLY, REPLY, REPLY.replace("paper", "linen"), "OK. [[remember:{oops}]]"):
            reply = scripted(db, store, text).run("s", MESSAGE)
            assert "[[remember" not in reply.text
    assert counts["entry"] == 4
    assert counts["self_tagged:parsed"] == 2
    assert counts["self_tagged:parse:invalid_note_json"] == 1
    assert counts["self_tagged:parse:quote_not_in_owner_turn"] == 1
    assert counts["inline:self_tagged:accepted"] == 2
    assert counts["inline:self_tagged:insert"] == counts["inline:self_tagged:no_insert"] == 1
    assert len(proposals) == 2
    note, = records(store)
    assert note["text"] == MESSAGE and note["sources"]


def test_parse_success_can_still_fail_evidence_review(setup):
    db, store = setup
    note = '[[remember:{"content":"Mira likes orchards.","quote":"about orchards"}]]'
    with trace(store) as (counts, proposals):
        scripted(db, store, "I checked. " + note).run("s", "Did you find anything about orchards?")
    assert counts["self_tagged:parsed"] == counts["inline:self_tagged:lookup_only"] == 1
    assert proposals[0][-1] == "lookup_only"
    assert not records(store)


def test_note_subjects_are_observable(setup):
    db, store = setup
    self_note = '[[remember:self:{"content":"I prefer maps.","quote":"I prefer maps."}]]'
    with trace(store) as (counts, proposals):
        scripted(db, store, "I prefer maps. " + self_note).run("s", "How about you?")
    assert counts["self:parsed"] == counts["inline:self:insert"] == 1
    assert proposals == [("inline", "self", "I prefer maps.", "accepted")]
    assert records(store)[0]["kind"] == "self"
