"""A later 'it' can name the earlier item without inheriting the lender or date."""
from contextlib import closing
import json

import pytest

from app.core.infra.chat_database import ChatDatabase, MessageRow
from app.core.memory.item_reference import prepare_item_references
from app.core.memory.memory_store import MemoryStore
from app.core.memory.recalled_report import recalled_report, STALE_REPORT
from app.core.memory.observation_receipts import (
    earlier_observation_current, longitudinal_sources_current,
)
from tests.test_memory_extractor_watermark import _build, _FakeOllama


def row(mid, content, role="user", session="s"):
    return MessageRow(id=mid, role=role, session_id=session, content=content, token_count=5,
                      created_at="2026-12-01T10:00:00+00:00")


LOAN = row(1, "I borrowed a red tent from Lee.")
SALE = row(10, "I bought it.")


def proposal(*rows):
    return dict(content="Robin bought the tent from Lee.", kind="event", salience=0.7,
                destination="memory", basis="reported",
                evidence=[dict(message_id=r.id, quote=r.content) for r in rows])


@pytest.mark.parametrize("history", [
    [], [row(1, LOAN.content, "assistant")], [row(1, LOAN.content, session="elsewhere")],
    [LOAN, row(2, "I borrowed a blue cot.")],
    [LOAN, row(2, "What about the lantern?", "assistant")],
    [LOAN, row(2, "It was a different tent.")],
    [LOAN, row(2, "Actually I returned it.")],
    [LOAN, *[row(i, "Nice!", "assistant") for i in range(2, 10)]],
])
def test_no_guess_without_unique_continuous_reference(history):
    assert prepare_item_references([proposal(SALE)], [SALE], history, "s", "Robin") == []


@pytest.mark.parametrize("line", [
    "I might buy it.", "I didn't buy it.", "I bought it for Jo.", "I bought a red tent.",
])
def test_other_claims_stay_with_ordinary_admission(line):
    other = row(2, line)
    candidates = [proposal(other)]
    assert prepare_item_references(candidates, [other], [LOAN], "s", "Robin") == candidates


def test_one_purchase_and_one_loan_even_with_overlapping_proposals():
    single = dict(proposal(LOAN), content="Robin borrowed a red tent from Lee.")
    combined = proposal(LOAN, SALE)
    result = prepare_item_references(
        [single, combined, proposal(SALE)], [LOAN, SALE], [], "s", "Robin")
    assert [c["content"] for c in result] == [single["content"], "Robin bought the red tent."]
    assert result[1]["evidence"] == proposal(SALE)["evidence"]
    assert result[1]["item_context"]["quote"] == LOAN.content
    assert prepare_item_references([combined], [SALE], [LOAN], "s", "Robin") == result[1:]


def test_keep_cited_loan_if_a_second_item_intervenes():
    result = prepare_item_references([proposal(LOAN, SALE)],
                                     [LOAN, row(2, "I saw a stool."), SALE], [], "s", "Robin")
    assert [c["content"] for c in result] == ["Robin borrowed a red tent from Lee."]


def test_no_expansion_of_invalid_or_inferred_evidence():
    wrong = proposal(row(10, "I finally bought it."))
    inferred = dict(proposal(SALE), basis="inferred")
    assert not prepare_item_references([wrong, inferred], [SALE], [LOAN], "s", "Robin")


@pytest.mark.parametrize("edited", [1, 5])
def test_reopened_purchase_checks_both_reports(tmp_path, edited):
    path = tmp_path / "notes.db"
    db = ChatDatabase(path)
    last = row(5, "I just purchased it.")
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        for r in [LOAN, row(2, "How was it?", "assistant"), row(3, "I loved it."),
                  row(4, "Great!", "assistant"), last]:
            assert db.add_message("s", r.role, r.content) == r.id
        client = _FakeOllama([json.dumps({"memories": [proposal(LOAN, last)]})])
        worker = _build(db, client, store=store, min_window_messages=2, think=False,
                        context_window=lambda: 8192, user_display_name_provider=lambda: "Robin",
                        user_id_provider=lambda: "fixture")
        assert worker.extract_for_session("s") == 2
    with closing(MemoryStore(path)) as store:
        notes = {m.source_message_id: m for m in store.list_recent()}
        assert notes[1].content == "Robin borrowed a red tent from Lee."
        purchase = notes[5]
        assert purchase.content == "Robin purchased the red tent."
        assert purchase.metadata["admission"]["source_message_ids"] == [5]
        assert earlier_observation_current(purchase, store)
        assert longitudinal_sources_current(purchase, store)
        assert recalled_report(purchase, store) is None  # Render the resolved note, not bare "it".
        conn = store._get_conn()
        conn.execute("UPDATE messages SET content='Correction' WHERE id=?", (edited,))
        conn.commit()
        assert not earlier_observation_current(purchase, store)
        assert not longitudinal_sources_current(purchase, store)
        assert recalled_report(purchase, store) is STALE_REPORT
        assert longitudinal_sources_current(notes[1], store) == (edited != 1)
