from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory import detail_repair as repair
from app.core.memory.memory_store import MemoryStore
from app.core.memory.observation_receipts import longitudinal_sources_current
from app.core.memory.recall_records import memory_record
from app.core.proactive.cue_store import CueStore


OLD = "Mira chose cream paper for the concert poster."
NEW = "Mira chose blue paper for the concert poster."
OTHER = "Mira chose cream paper for the dinner poster."


@pytest.mark.parametrize(("answer_text", "expected"), [
    ("Green paper. Sorry, I meant maybe blue paper.", True),
    ("Perhaps royal blue?", True),
    ("Blue paper? I really don't remember.", True),
    ("Maybe green paper. Sorry, I meant blue paper.", False),
    ("Green paper. Sorry, I meant blue paper.", False),
    ("Blue paper. Maybe we should go for lunch.", False),
    ("I think I chose blue paper for the dinner poster.", False),
])
def test_immediate_guidance_tracks_the_final_answer_to_the_previous_question(answer_text, expected):
    question = "Was it cream paper you chose for the concert poster?"
    assert bool(repair.tentative_reply_guidance(answer_text, question)) == expected
    for previous in ("How has your week been?", question + " Was it expensive?"):
        assert not repair.tentative_reply_guidance(answer_text, previous)


@pytest.fixture
def env(tmp_path):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        pool = CueStore(db, user_id="mira")
        connection = "mira:studio"
        vec = np.array([1., 0.], dtype=np.float32)
        source_id = db.add_message(connection, "user", "I printed both posters.")
        def add(text):
            return store.add(text, "event", vec, confidence=.4, salience=.8,
                             source_session=connection, source_message_id=source_id,
                             skip_dedupe=True)
        row, other = add(OLD), add(OTHER)
        host = SimpleNamespace(_chat_db=db, _memory_store=store, _user_id="mira",
                               _cue_pool_store=lambda: pool, session_key=connection,
                               _embedder=SimpleNamespace(embed=lambda _: vec))
        spec = repair.offer(row, "Mira", "I'm printing the poster again.")
        cid = pool.add("long_arc_callback", row.content, repair.render(spec),
                       payload={**spec, "memory_id": row.id})
        pool.mark_surfaced(cid)
        yield host, pool, row, other, cid


def ask(env, text=None):
    host, pool, _, _, cid = env
    cue = pool.get(cid)
    question = text or cue.payload["question"]
    mid = host._chat_db.add_message(host.session_key, "assistant", question)
    return repair.record_ask(host, cue, mid), mid


def answer(env, text, session=None):
    host, pool, _, _, cid = env
    uid = host._chat_db.add_message(session or host.session_key, "user", text)
    return repair.settle(host, pool.get(cid), uid), uid


def test_exact_repair_updates_only_the_asked_row_and_preserves_receipts(env):
    host, pool, target, sibling, cid = env
    ok, aid = ask(env)
    assert ok
    assert not repair.record_ask(host, pool.get(cid), aid)
    assert pool.get(cid).ask_count == 1
    ok, uid = answer(env, "I chose blue paper for the concert poster.")
    assert ok
    row = host._memory_store.get(target.id)
    assert row.content == NEW and row.metadata["original_content"]["content"] == OLD
    assert row.metadata["memory_origin"]["writer"] == "memory_repair"
    assert host._memory_store.get(sibling.id).content == OTHER
    record = memory_record(row, store=host._memory_store, db=host._chat_db, user_id="mira")
    assert [aid, uid] == record["source_message_ids"][-2:]
    assert longitudinal_sources_current(row, host._memory_store)
    assert not repair.settle(host, pool.get(cid), uid)
    conn = host._chat_db._get_conn()
    with conn:
        conn.execute("UPDATE messages SET content='edited' WHERE id=?", (uid,))
    assert not longitudinal_sources_current(row, host._memory_store)


@pytest.mark.parametrize("reply", ["I chose blue paper for the dinner poster.", "Blue paper?",
                                  "Maybe blue paper.", "No idea.", "I found some blue paper.",
                                  "Blue paper.", "Yes.",
                                  "I chose blue or cream paper for the concert poster."])
def test_unrelated_uncertain_or_unseen_short_answer_does_not_change_the_detail(env, reply):
    host, _, target, _, _ = env
    assert ask(env)[0]
    assert not answer(env, reply)[0]
    unresolved = host._memory_store.get(target.id)
    assert unresolved.content == OLD
    record = memory_record(unresolved, store=host._memory_store, db=host._chat_db, user_id="mira")
    assert "cream" not in record["text"] and "concert poster" in record["text"]


@pytest.mark.parametrize("interruption", ["edit", "superseded", "intervening", "session"])
def test_stale_question_cannot_update_memory(env, interruption):
    host, _, row, _, _ = env
    assert ask(env)[0]
    session = host.session_key
    if interruption == "edit":
        host._memory_store.update(row.id, content="Mira printed a small concert poster.")
    elif interruption == "superseded":
        host._memory_store.update(row.id, metadata={"superseded_by": 123}, metadata_merge=True)
    elif interruption == "intervening":
        host._chat_db.add_message(session, "user", "Let's talk later.")
    else:
        session = "mira:another"
    assert not answer(env, "I chose blue paper for the concert poster.", session=session)[0]
    assert not host._memory_store.get(row.id).metadata.get("memory_repair")


def test_known_or_sensitive_detail_and_question_about_another_item(env):
    host, _, row, _, _ = env
    assert not repair.offer(row, "Mira", "I'm making a memorial poster.")
    assert repair.leave_alone(row, "I'm making a memorial poster.")
    assert not ask(env, "Was it cream paper you chose for the dinner poster?")[0]
    conn = host._chat_db._get_conn()
    with conn:
        conn.execute("UPDATE messages SET content=? WHERE id=?",
                     ("I chose cream paper for the concert poster.", row.source_message_id))
    assert repair.original_answers(host._chat_db, row)


@pytest.mark.parametrize("reply", ["It was bright blue, not cream.", "Not cream — bright blue.",
                                  "Not cream, bright blue paper.", "Not cream - bright blue.",
                                  "Not cream, it was bright blue.", "Not cream. I chose blue."])
def test_delivered_contrast_replaces_only_the_named_material(env, reply):
    host, _, target, _, _ = env
    host.delivery_ledger = lambda: SimpleNamespace(
        evidence_for=lambda *_, **__: {"question_delivery": "text_presented"})
    assert ask(env)[0]
    assert answer(env, reply)[0]
    expected = "bright blue" if "bright blue" in reply else "blue"
    assert host._memory_store.get(target.id).content == OLD.replace("cream", expected)


@pytest.mark.parametrize("reply", ["Not ivory — bright blue.", "Not cream — for the other poster.",
                                  "Not cream — maybe bright blue.", "Not cream — blue or green.",
                                  "Not cream, it was something else.", "Not cream, she chose blue.",
                                  "Not cream. I packed blue.", "Not cream. I chose no paper."])
def test_contrast_requires_one_matching_old_value_and_one_clear_replacement(env, reply):
    host, _, target, _, _ = env
    host.delivery_ledger = lambda: SimpleNamespace(
        evidence_for=lambda *_, **__: {"question_delivery": "text_presented"})
    assert ask(env)[0]
    assert not answer(env, reply)[0]
    assert host._memory_store.get(target.id).content == OLD


def test_low_salience_and_confident_rows_do_not_offer_repairs(env):
    host, _, row, _, _ = env
    for fields in ({"salience": .4}, {"salience": .8, "confidence": .9}):
        memory = host._memory_store.update(row.id, **fields)
        assert not repair.offer(memory, "Mira", "Back to my poster.")


@pytest.mark.parametrize(("reply", "delivered", "accepted"), [
    ("Green paper. Sorry, I meant blue paper.", True, True),
    ("Green paper — I meant blue paper.", True, True),
    ("Green paper, I meant blue paper.", False, False),
    ("Green paper. Sorry, I meant maybe blue paper.", True, False),
    ("Green paper. Sorry, I meant the dinner poster.", True, False),
    ("For the dinner poster, I meant blue paper.", True, False),
])
def test_self_correction_in_one_answer(env, reply, delivered, accepted):
    host, _, target, sibling, _ = env
    if delivered:
        host.delivery_ledger = lambda: SimpleNamespace(
            evidence_for=lambda *_, **__: {"question_delivery": "text_presented"})
    assert ask(env)[0]
    saved, _ = answer(env, reply)
    assert saved == accepted
    row = host._memory_store.get(target.id)
    assert row.content == (NEW if accepted else OLD)
    if accepted:
        assert row.metadata["memory_repair"]["sources"][-1]["quote"] == reply
    assert host._memory_store.get(sibling.id).content == OTHER


def test_open_project_keeps_comparisons_and_independent_evidence():
    def hit(text, *, opened=False, pinned=False):
        return SimpleNamespace(text=text, detail_open=opened, memory_pinned=pinned, source="memory")

    concert = hit(OLD, opened=True)
    dinner = hit(OTHER)
    paint = hit("Mira chose blue paint for the dinner poster.")
    guest = hit(OTHER.replace("Mira", "Alex"))
    pinned = hit(OTHER, pinned=True)
    hits = [concert, dinner, paint, guest, pinned]
    assert repair.project_scoped_hits(hits, "Back to the concert poster.") == [
        concert, paint, guest, pinned]
    for query in ("Compare with the concert poster.", "I have a poster.",
                  "Any ideas I could reuse for the concert poster?",
                  "I brought the concert poster and the dinner poster."):
        assert repair.project_scoped_hits(hits, query) == hits
