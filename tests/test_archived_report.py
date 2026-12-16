from contextlib import closing
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.conversation.archived_report import (
    archive_contract, archived_report, numbered_statements,
)
from app.core.conversation.clarification_reply import (
    REPORT_GUIDANCE, report_subject, report_version,
)
from app.core.conversation.conversation_link import report_reply
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.rag.rag_retriever import RagRetriever
from app.core.session.prompt_assembler import PromptAssembler
from app.llm.token_utils import estimate_tokens
from scripts.episode_chat_replay import ReplayContext


NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)


def statements(system):
    return (text for _, text in numbered_statements(system))


@pytest.fixture
def db(tmp_path):
    database = ChatDatabase(tmp_path / "report.db")
    with closing(database._get_conn()), timephrase.scoped_now(lambda: NOW):
        yield database


def add(db, content, *, key="r:old", days=65, role="user", minutes=0):
    with timephrase.scoped_now(lambda: NOW - timedelta(days=days) + timedelta(minutes=minutes)):
        return db.add_message(key, role, content)


def read(db, subject="awning", *, key="r:new", hits=(), budget=450, limit=6):
    return archived_report(db, key, subject, hits, budget, estimate_tokens,
                           tz_name="UTC", limit=limit)


def test_comparison_keeps_both_property_forms(db):
    first = "The last stretch of the coast walk has no shade."
    second = "The garden path is shaded."
    a = add(db, first)
    b = add(db, second)
    add(db, "The sculpture is multishaded.")
    system = read(db, "shade on each walk")[0]
    assert set(statements(system)) == {first, second}
    assert report_reply(dict(status="supported", ids=[b, a]), [], system) == (
        "You said the last stretch of the coast walk has no shade, and the garden path is shaded.")


def pointer(mid, kind="message"):
    record = (SimpleNamespace(message_id=mid) if kind == "message"
              else SimpleNamespace(source_message_id=mid))
    return SimpleNamespace(source=kind, record=record, text="Stale summary with a guessed cause.")


def test_matching_event_does_not_move_a_detail_between_people(db):
    time = add(db, "Jun's exhibition opens at noon.")
    place = add(db, "Noah’s exhibition is at the gallery.")
    assert read(db, "where Jun's exhibition is", hits=[pointer(place)])[1] == [time]
    assert read(db, "where Noah's exhibition is")[1] == [place]
    archive = read(db, "where Jun's exhibition is")[0]
    memory = 'Snippets you remembered from past chats:\n- Robin said: "Jun opens at noon."'
    assert report_reply({"value": None}, [], archive + "\n" + memory) == (
        "I don't see that detail in the messages I found.")
    assert set(read(db, "where Jun's and Noah's exhibitions are",
                    hits=[pointer(place), pointer(time)])[1]) == {time, place}


def test_old_report_and_immediate_correction_without_an_index(db):
    old = add(db, "The awning was blue.")
    add(db, "Was it striped?", role="assistant")
    fix = add(db, "Actually, it was green.", minutes=2)
    add(db, "I bought a paper kite.", minutes=3)
    add(db, "Actually, it was red.", minutes=4)
    add(db, "What did I say about the awning", key="r:new", days=0)
    text, ids = read(db)
    assert ids == [old, fix]
    assert list(statements(text)) == ["The awning was blue.", "Actually, it was green."]
    assert read(db, budget=4) == ("", [])
    assert read(db, limit=0) == ("", [])
    assert read(db, limit=1)[1] == [fix]
    assert estimate_tokens(text) <= 450
    assert len(archive_contract("x" * 120)) + 2 <= len(REPORT_GUIDANCE)
    assert len(archive_contract("x" * 120, pair=True)) + 2 <= len(REPORT_GUIDANCE)
    assert len(archive_contract("where " + "x" * 114, pair=True)) + 2 <= len(REPORT_GUIDANCE)


@pytest.mark.parametrize("request_text,version", [
    ("What did I originally tell you about my desk?", "first"),
    ("What did I settle on for my desk?", "latest"),
    ("What did I finally decide about my desk?", "latest"),
    ("What did I say about my desk?", ""),
])
def test_version_and_subject_are_separate(request_text, version):
    assert report_subject(request_text) == "my desk"
    assert report_version(request_text) == version
    assert len(archive_contract("x" * 120, version=version)) + 2 <= len(REPORT_GUIDANCE)
    assert not report_subject("What should I settle on for my desk?")


@pytest.mark.parametrize("kind", ["memory", "message"])
def test_semantic_pointer_only_locates_eligible_originals(db, kind):
    stored = add(db, "It was bitter.", days=220)
    bad = [add(db, "Secret.", key="other:a", days=220),
           add(db, "Private.", key="r:noremember", days=220),
           add(db, "Sweet.", role="assistant", days=220),
           add(db, "Was it sour?", days=220), add(db, "[[remember:hot]]"),
           add(db, "Future.", days=-2), 9999]
    hits = [pointer(mid, kind) for mid in [stored, *bad]]
    text, ids = read(db, "taste", hits=hits)
    assert ids == [stored]
    assert list(statements(text)) == ["It was bitter."]
    assert report_reply(dict(quote="It was bitter.", value="bitter"), [], text)
    assert not report_reply(dict(quote=hits[0].text, value="cause"), [], text)
    assert not list(statements(text[:-1]))
    for key in ("r:noremember", "r:", ":new", "new"):
        assert read(db, key=key, hits=hits) == ("", [])
    db.delete_message_rows("r:old", [stored])
    assert read(db, "taste", hits=hits) == ("", [])


def test_date_filter_and_same_session_when_original_has_left_history(db):
    mid = add(db, "My awning is green.", days=1, key="r:new")
    old = add(db, "The awning is blue.", days=40)
    assert read(db, "the awning yesterday", hits=[pointer(old)])[1] == [mid]
    assert read(db, "the awning")[1] == [old, mid]
    assert read(db, "the awning today", hits=[pointer(old)]) == ("", [])


def test_wider_search_only_on_miss_reuses_one_turn_embedding_and_sql_scan(db, monkeypatch):
    mid = add(db, "The library was silent.")
    scan = Mock(wraps=db.messages_in_range)
    monkeypatch.setattr(db, "messages_in_range", scan)
    wider = Mock(return_value=[pointer(mid)])
    for query in ("library", "volume"):
        _, ids = archived_report(db, "r:new", query, [], 450, estimate_tokens, neighbors=wider)
        assert ids == [mid]
        assert wider.call_count == int(query == "volume")
    assert scan.call_count == 2
    store = Mock()
    vector = [0.2, 0.1]
    with closing(RagRetriever(store, Mock(), include_messages=False)) as rag:
        assert rag.report_neighbors(vector) == []
    with closing(RagRetriever(store, Mock())) as rag:
        assert rag.report_neighbors(None) == []
        store.search_messages.assert_not_called()
        rag.report_neighbors(vector)
        store.search_messages.assert_called_once_with(vector, top_k=8, min_score=0.0)


def test_same_session_eviction_keeps_source_only_in_the_archive_region(db, tmp_path):
    source = "The market bag weighed roughly three kilos."
    add(db, source, key="r:chat")
    # The packer skips messages that don't fit, so finish with plenty of short turns.
    for i in range(240):
        add(db, f"Note {i}. Unrelated news.", key="r:chat", days=1)
    host = ReplayContext(db, None, None, None, SimpleNamespace(memory=SimpleNamespace()))
    prompt = PromptAssembler(db, persona_path=tmp_path / "fiction.txt", continuity_max_messages=0)
    prompt.set_relevant_context_provider(host.build_relevant_context)
    messages, tel = prompt.assemble_with_budget(
        "r:chat", "What did I say about the market bag?", context_window=4096, response_budget=320)
    assert all(source not in m["content"] for m in messages[1:])
    assert list(statements(messages[0]["content"])) == [source]
    assert tel.opinion_guidance == REPORT_GUIDANCE


def test_archived_read_can_only_speak_selected_in_scope_rows(db):
    a = add(db, "The awning was blue.")
    add(db, "It was red.", role="assistant")
    b = add(db, "Correction, the awning was green.", days=61)
    text, _ = read(db)
    result = dict(status="supported", ids=[b, a], described="It was red.")
    reply = report_reply(result, [], text)
    assert reply.index("blue") < reply.index("green") and "red" not in reply
    for invalid in ([a, b, b], [True], [9999], [a + 1], [], None):
        assert not report_reply(dict(result, ids=invalid), [], text)


def test_empty_chat_uses_report_guidance_only_for_a_matching_enabled_lookup(db, tmp_path):
    source = "The bicycle bell barely made a sound."
    add(db, source)
    agent = SimpleNamespace(rag_direct_recall_enabled=True)
    host = ReplayContext(db, None, None, None, SimpleNamespace(memory=SimpleNamespace(),
                                                             agent=agent))
    prompt = PromptAssembler(db, persona_path=tmp_path / "fiction.txt", continuity_max_messages=0)
    prompt.set_relevant_context_provider(host.build_relevant_context)
    for enabled, question, expected in (
        (True, "What did I tell you about the bicycle bell?", True),
        (True, "Do you remember what I said about the bicycle?", True),
        (True, "What did I say about the garden?", False),
        (True, "I rode a bicycle.", False),
        (False, "What did I tell you about the bicycle bell?", False),
    ):
        agent.rag_direct_recall_enabled = enabled
        messages, tel = prompt.assemble_with_budget(
            "r:new", question, context_window=8192, response_budget=320)
        assert len(messages) == 2
        assert (source in messages[0]["content"]) == expected
        assert (tel.opinion_guidance == REPORT_GUIDANCE) == expected
        if "garden" in question:
            assert "couldn't find" in tel.decision_reply
        else:
            assert not tel.decision_reply
