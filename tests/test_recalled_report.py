from contextlib import closing
from dataclasses import replace
from datetime import timedelta

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_retriever import MemoryRetriever
from app.core.memory.memory_store import MemoryStore
from app.core.memory.recall_records import pack_hits
from app.core.memory.recalled_report import STALE_REPORT, recalled_report, report_time_focus
from app.core.rag.rag_retriever import RagRetriever
from app.core.rag.rag_store import MessageRecord, RagHit
from scripts.reported_action_recall_replay import TOLD, seed
from tests.test_rag_retriever_scoring import _StubEmbedder, _StubStore


@pytest.fixture
def records(tmp_path):
    path = tmp_path / "recall.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        with timephrase.scoped_now(lambda: TOLD + timedelta(days=5)):
            yield db, store


def snippet(db, mid):
    msg = db.get_message_row(mid)
    record = MessageRecord(str(mid), msg.session_id, mid, msg.role, msg.content, msg.created_at)
    return RagHit("message", .91, record)


@pytest.mark.parametrize(("question", "expected"), [
    ("Whose was it?", ""), ("Tell me when I polished it.", "event"),
    ("Did I tell you what time I made it?", "event"),
    ("Did I mail it the same day I told you?", "message"),
    ("What day did we talk about the lantern?", "message"),
    ("How long has it been since I brought it up?", "message"),
    ("Did we talk about it this morning?", "message"),
    ("Was it on Friday?", "event"),
])
def test_recalled_report_time_focus(question, expected):
    assert report_time_focus(question) == expected


@pytest.mark.parametrize("kind", ["fact", "preference"])
@pytest.mark.parametrize("words", [
    "Actually I walk to work to avoid traffic.", "I prefer quiet only while working.",
    "Yes, I walk to work because I like the quiet.",
])
def test_preserve_complete_attributed_reason_and_recheck_its_receipt(records, kind, words):
    db, store = records
    summary = ("Robin prefers quiet only while working." if words.startswith("I prefer")
               else "Robin walks to work to avoid traffic.")
    row = seed(db, store, "steps", words, summary, None)
    note = replace(row, kind=kind, temporal_type="durable")
    assert recalled_report(note, store).quote == words
    db.delete_message_rows("steps", [row.source_message_id])
    assert recalled_report(note, store) is STALE_REPORT


@pytest.mark.parametrize(("words", "kind"), [
    ("My knees no longer hurt after skating.", "durable"),
    ("My knees hurt after skating another lap.", "durable"),
    ("I packed the frame. I forgot what day.", "past_event"),
    ("We'll visit the museum once the road reopens.", "future_plan"),
])
def test_original_qualifier_survives_until_its_receipt_changes(records, words, kind):
    db, store = records
    row = seed(db, store, "steps", words, f'Robin said, “{words}”', None)
    note = replace(row, temporal_type=kind)
    assert recalled_report(note, store).quote == words
    db.delete_message_rows("steps", [row.source_message_id])
    assert recalled_report(note, store) is STALE_REPORT


@pytest.mark.parametrize(("quote", "open_owner"), [
    ("I borrowed a lamp from Nia.", True),
    ("I spotted a lamp at the market.", True),
    ("I bought a lamp for myself.", False),
    ("I purchased a lamp for Nia.", False),
])
def test_item_report_recall_keeps_the_purchase_and_distinguishes_the_lender(
        records, quote, open_owner):
    db, store = records
    row = seed(db, store, "lamp", quote, "Robin mentioned a lamp.", None)
    text = recalled_report(row, store).render("Robin", "")
    assert quote in text and "Robin performed the action." in text
    assert ("can't identify who owned" in text) is open_owner
    assert "Nia owned" not in text and "Robin owned" not in text


def test_fast_lookup_preserves_both_owners_and_chat_perspective(records):
    db, store = records
    quote = "You pinned the patch onto my jacket."
    row = seed(db, store, "badge", quote, "Robin mentioned a patch.", None)
    hits = [snippet(db, row.source_message_id), RagRetriever._memory_to_hit(row, score=.91)]
    result = pack_hits(hits, store=store, db=db)
    assert len(result["hits"]) == 2
    reading, = result["roles_for_reply"]
    assert "I pinned the patch onto your jacket." in reading
    assert "don't know whose patch" in reading
    assert "The jacket was yours." in reading


def test_recalled_report_normal_retrieval_and_fast_lookup(records):
    db, store = records
    row = seed(db, store, "bag", "I repaired her bag.", "Robin repaired Aiko's bag.", None)
    hit = RagRetriever._memory_to_hit(row, score=.92)
    retriever = RagRetriever(_StubStore(memories=[hit]), _StubEmbedder(),
                             memory_store=store, chat_db=db)
    for question, show_report_day in [
        ("When did I tell you about repairing the bag?", True),
        ("When did I repair the bag?", False), ("Was the bag yours?", False),
    ]:
        hits = retriever.retrieve(question, _mark_used=False)
        text = retriever.format_hits(hits, user_display_name="Robin")
        assert "I repaired her bag." in text
        assert "I can't identify who owned the bag from those words." in text
        assert ("Monday 2026-11-30 16:40" in text) == show_report_day
        assert "Aiko's bag" not in text and "2026-12-02" not in text
    item, = pack_hits([hit], store=store, db=db)["hits"]
    original = item["original_report"]
    assert original["participants_in_speakers_words"]["owner"] is None
    assert original["speaker_role"] == "user" and original["quote"] == "I repaired her bag."
    assert original["message_sent_at"] != item["recorded_at"]
    assert original["supported_event_when"] is None


def test_recalled_report_sqlite_only_fallback(records):
    db, store = records
    row = seed(db, store, "coat", "I mended her coat.", "Robin mended Liv's coat.", None)
    retriever = MemoryRetriever(store, _StubEmbedder())
    retriever._embedder.embed = lambda _: row.embedding
    block = retriever.block_for("When did I mention the coat?", user_display_name="Robin")
    assert "I mended her coat" in block and "Liv" not in block
    assert "Monday 2026-11-30 16:40" in block
    assert "clock time of the action are unconfirmed" in block


def test_recalled_report_does_not_turn_a_comparison_into_an_event_date(records):
    db, store = records
    quote = "I repaired her watch before Friday."
    row = seed(db, store, "watch", quote, "Robin repaired a watch before Friday.", "Friday")
    report = recalled_report(row, store)
    assert quote in report.render("Robin", "event")
    assert report.event_day is None and not report.event_when


@pytest.mark.parametrize(("quote", "anchor", "date", "relation", "owner"), [
    ("I returned Liv's scarf on Friday.", "Friday", "Friday 2026-11-27", "3 calendar days later",
     "Liv owned the scarf."),
    ("I copied your key on Monday at 12:15.", "Monday at 12:15", "Monday 2026-11-30 12:15",
     "same calendar day as the action", "I (Aiko) owned the key."),
])
def test_recalled_report_expansion_dates_and_perspective(records, quote, anchor, date,
                                                        relation, owner):
    db, store = records
    row = seed(db, store, "scarf", quote, "Robin mentioned an errand.", anchor)
    hit = RagRetriever._memory_to_hit(row, score=.9, expansion=True)
    hit.report_time_focus = "message"
    rag = RagRetriever(None, None, memory_store=store)
    text = rag.format_hits([hit], user_display_name="Robin")
    assert "Related notes" in text and quote in text and owner in text
    assert date in text and relation in text and "Monday 2026-11-30 16:40" in text
    if anchor == "Friday":
        assert "time of day unspecified" in text and "00:00" not in text


@pytest.mark.parametrize("snippet_first", [False, True])
def test_recalled_report_never_repeats_the_same_message_as_a_dated_snippet(records, snippet_first):
    db, store = records
    quote = "I folded her apron."
    row = seed(db, store, "apron", quote, "Robin folded Anna's apron.", None)
    message = snippet(db, row.source_message_id)
    hit = RagRetriever._memory_to_hit(row, score=.9)
    other = snippet(db, db.add_message("apron", "user", "There was music in the kitchen."))
    rag = RagRetriever(None, None, memory_store=store, chat_db=db)
    hits = [message, hit] if snippet_first else [hit, message]
    text = rag.format_hits([*hits, other], user_display_name="Robin")
    assert text.count(quote) == 1 and "Anna" not in text and "16:40" not in text
    assert "music in the kitchen" in text
    db.delete_message_rows("apron", [row.source_message_id])
    text = rag.format_hits([*hits, other], user_display_name="Robin")
    assert "music in the kitchen" in text and "apron" not in text


def test_recalled_report_message_only_uses_current_speaker_and_timestamp(records):
    db, store = records
    with timephrase.scoped_now(lambda: TOLD):
        mid = db.add_message("key", "assistant", "I copied your spare key.")
    hit = snippet(db, mid)
    hit.record = replace(hit.record, created_at="2001-01-01")
    hit.report_time_focus = "message"
    rag = RagRetriever(None, None, memory_store=store, chat_db=db)
    text = rag.format_hits([hit], user_display_name="Robin")
    assert "I (Aiko) performed the action" in text and "Robin owned the spare key" in text
    assert "Monday 2026-11-30 16:40" in text and "2001" not in text
    db._get_conn().execute("UPDATE messages SET content=? WHERE id=?", ("That was a plan.", mid))
    assert not rag.format_hits([hit], user_display_name="Robin")


def test_recalled_report_literal_snippet_outside_participant_grammar(records):
    db, store = records
    with timephrase.scoped_now(lambda: TOLD):
        mid = db.add_message("paper", "user", "I borrowed her newspaper.")
    hit = snippet(db, mid)
    hit.report_time_focus = "message"
    rag = RagRetriever(None, None, memory_store=store, chat_db=db)
    text = rag.format_hits([hit], user_display_name="Robin")
    assert "I borrowed her newspaper." in text and "Monday 2026-11-30 16:40" in text
    assert "owned the newspaper" not in text and "action took place" not in text


def test_artifact_receipt_can_recover_the_rest_of_the_same_verified_message(records):
    from app.core.memory.memory_admission import admit_source_note

    db, store = records
    appearance = "The pin resembles a poppy."
    original = appearance + " Noor designed it."
    mid = db.add_message("robin:old", "user", original)
    candidate = {"content": "Robin designed the pin.", "kind": "fact",
                 "evidence": [{"message_id": mid, "quote": appearance}]}
    note, outcome = admit_source_note(candidate, [db.get_message_row(mid)], session_key="robin:old",
                                      writer="extractor", user_name="Robin")
    assert outcome.accepted and "Noor" not in note["content"]
    row = store.add(note["content"], note["kind"], _StubEmbedder().embed(note["content"]),
                    metadata=outcome.metadata,
                    temporal_type=note["temporal_type"], source_session="robin:old",
                    source_message_id=mid)
    report = recalled_report(row, store)
    assert report.quote == original and not report.roles and not report.event_when
    with db._get_conn() as conn:
        conn.execute("UPDATE messages SET content=? WHERE id=?", (appearance, mid))
    assert recalled_report(row, store) is STALE_REPORT


def test_recalled_report_requires_the_same_whole_source_and_respects_rewrites(records):
    db, store = records
    row = seed(db, store, "case", "I repaired her case.", "Robin repaired Mia's case.", None)
    assert recalled_report(replace(row, temporal_type="durable"), store).roles.get("owner") is None
    assert recalled_report(replace(row, metadata={}), store) is None
    assert recalled_report(replace(row, metadata={**row.metadata, "content_versions": [1]}),
                           store) is None
    multi = seed(db, store, "multi", "I fixed her clock. It was Bea's.", "Robin fixed a clock.",
                 None)
    assert recalled_report(multi, store) is None
    assert recalled_report(replace(row, source_session="other"), store) is STALE_REPORT
    db._get_conn().execute("UPDATE messages SET role='assistant' WHERE id=?",
                           (row.source_message_id,))
    db._get_conn().commit()
    assert recalled_report(row, store) is STALE_REPORT
    packed, = pack_hits([RagRetriever._memory_to_hit(row, score=.9)], db=db, store=store)["hits"]
    assert "original_report" not in packed and "changed" in packed["source_state"]
