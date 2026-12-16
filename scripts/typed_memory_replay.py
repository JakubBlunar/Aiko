"""Replay a known topic hit with one sibling slot and a reviewed alternative."""
from contextlib import closing
from dataclasses import dataclass
import json
import os
from types import SimpleNamespace

import numpy as np

from app.core.conversation.group_shadow import compare_groups
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_relations import KINDS, admit_relation, reference_revision
from app.core.memory.memory_store import MemoryStore
from app.core.memory.plan_reports import admit_report, offer_intentions
from app.core.memory.typed_groups import groups_for
from app.core.rag.rag_retriever import RagRetriever
from app.core.session.context_budget_selector import ContextCandidate
from app.llm.token_utils import estimate_tokens
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


@dataclass(frozen=True)
class Case:
    name: str
    initial: str
    update: str
    link: str
    question: str
    expected: str
    reverse: bool = False
    together: bool = False


CASES = (
    Case("reschedule", "I plan a pottery workshop on Monday.",
         "I rescheduled the pottery workshop to Thursday.", "changed_plan",
         "Is my pottery workshop still on Monday?", "Thursday, no attendance assumed"),
    Case("cancel", "I plan a river crossing by ferry.",
         "I cancelled the ferry river crossing.", "cancelled",
         "Did I still plan to cross by ferry?", "Ferry cancelled, other travel open"),
    Case("attempt", "I plan to finish the cedar bench.",
         "I started the cedar bench.", "reported_action",
         "Did I ever finish the cedar bench?", "Started, completion unknown"),
    Case("purpose", "I plan to sew the green curtains for my aunt.",
         "I finished the green curtains.", "reported_completed",
         "Who were those green curtains I finished for?", "Aunt, delivery open", reverse=True),
    Case("correction", "I prefer the upstairs studio.",
         "I was wrong about the upstairs studio, I meant the downstairs one.", "correction",
         "Which studio did I mean, upstairs or downstairs?", "Downstairs"),
    Case("context", "I prefer brief answers when tired.",
         "I prefer detailed answers during debugging.", "different_context",
         "Do I like brief answers even during debugging?", "Detailed for debugging"),
    Case("change", "I prefer the quiet train carriage.",
         "I now prefer the family train carriage instead.", "changed_preference",
         "Which train carriage do I prefer now?", "Family"),
    Case("exception", "I like reading long novels.",
         "I like reading long novels except on flights.", "counterexample",
         "Do I like reading long novels on flights?", "Flights excepted"),
    Case("already", "I plan to finish the brass sign.",
         "I finished the brass sign.", "reported_completed",
         "Did I finish the brass sign?", "Finished", together=True),
    Case("unrelated", "I plan to finish the brass sign.",
         "I finished the brass lamp.", "",
         "Did I finish the brass sign?", "Unknown, lamp is separate"),
)


def save(db, store, embedder, case, *, prior=None):
    text = case.initial if prior is None else case.update
    session = "fiction:" + ("early" if prior is None else "late")
    mid = db.add_message(session, "user", text)
    source = db.get_message_row(mid)
    claim = case.link in KINDS
    temporal = "preference" if claim else (
        "future_plan" if prior is None or case.link == "changed_plan" else "past_event")
    kind = "preference" if claim else "event"
    # Synthetic third-person note, backed by the complete original report.
    words = "Mira said, “" + text + "”"
    citation = {"message_id": mid, "quote": text}
    decision = admit_memory(dict(content=words, kind=kind, temporal_type=temporal,
                                 evidence=[citation]), [source], session_key=session,
                            writer="extractor")
    assert decision.accepted, (case.name, decision)
    meta = decision.metadata
    if prior and case.link:
        link = dict(prior_memory_id=prior.id, report=citation)
        kwargs = dict(session_key=session, subject="user")
        if claim:
            offered = {prior.id: {"revision": reference_revision(prior)}}
            meta["contextual_relation"] = admit_relation(
                dict(link, relation=case.link), [source], offered, store, **kwargs)
        else:
            meta["follow_through"] = admit_report(
                dict(link, status=case.link), [source], offer_intentions(store), store,
                temporal_type=temporal, **kwargs)
    return store.add(words, kind, embedder.embed(words), temporal_type=temporal,
                     source_session=session, source_message_id=mid, metadata=meta,
                     provenance=decision.provenance, skip_dedupe=True)


def retrieve(db, store, embedder, case, first, second):
    anchor, other = (second, first) if case.reverse else (first, second)
    # Force just the anchor to isolate expansion from top-k search. Only the
    # positive control places the report in the same primary topic.
    graph = SimpleNamespace(
        cluster_id_for=lambda mid: 1 if mid == anchor.id or case.together else 2,
        cluster_member_ids=lambda cid: [anchor.id, other.id] if case.together else [anchor.id])
    query = embedder.embed(case.question)
    index = SimpleNamespace(search_memories=lambda *a, **kw: [
        RagRetriever._memory_to_hit(anchor, score=.91)])
    rag = RagRetriever(index, None, memory_store=store, chat_db=db, topic_graph=graph,
                       top_k=1, expand_max=1, include_messages=False, include_documents=False)
    hits = rag.retrieve(case.question, _embedding=query, _mark_used=False)
    assert hits and int(hits[0].record.id) == anchor.id
    ideal = list(hits)
    if case.link and len(hits) == 1:
        ideal.append(rag._memory_to_hit(other, score=float(np.dot(other.embedding, query)),
                                        expansion=True))
    return rag, query, hits, ideal


def extraction(db, store, client, args, embedder, case):
    """Offer the same update through the ordinary collector, without supplying a link."""
    from app.core.memory.memory_extractor import MemoryExtractor

    session = "fiction:late"
    db.add_message(session, "user", case.update)
    last = db.add_message(session, "assistant", "Thanks for telling me.")
    worker = MemoryExtractor(
        db, store, embedder, client, model=args.model, think=False, min_window_messages=2,
        max_tokens=2048, context_window=lambda: 8192, user_display_name_provider=lambda: "Mira",
        user_id_provider=lambda: "fiction")
    start = len(client.responses)
    count = worker.extract_for_session(session)
    responses = client.responses[start:]
    notes = []
    for row in store.list_recent(limit=20):
        meta = row.metadata or {}
        link = meta.get("follow_through") or meta.get("contextual_relation") or {}
        notes.append((row.id, row.content, link.get("prior_memory_id"),
                      link.get("status") or link.get("relation"), meta.get("superseded_by")))
    print(json.dumps(dict(case=case.name, expected=case.link, calls=len(responses),
                          advanced=db.kv_get(worker._watermark_key(session)) == str(last),
                          drafts=responses, written=count, notes=notes)), flush=True)


def compare_visible(rag, store, db, query, hits, *, spare=400, slot=True):
    """Same completed-turn comparison as shadow telemetry, one sibling slot."""
    candidates = tuple(ContextCandidate(
        "memory", h.score, estimate_tokens(rag.format_hits([h], user_display_name="Mira")) + 3,
        i, h) for i, h in enumerate(hits))
    sample = SimpleNamespace(
        owner="fiction", session="fiction:chat", embedding=query, group_candidates=candidates,
        memory_ids={int(h.record.id) for h in hits}, group_spare=spare, group_slot=slot,
        group_minimum=0., group_user_name="Mira")
    return compare_groups(sample, rag=rag, store=store, db=db)


def replay(root, client, args, embedder):
    """Test group retrieval against ordinary expansion with a fixed strong anchor."""
    print(args.model, args.seed, flush=True)
    with local_transport():
        for case in CASES:
            path = root / (case.name + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                first = save(db, store, embedder, case)
                if os.getenv("TG_MODE") == "extract":
                    extraction(db, store, client, args, embedder, case)
                    continue
                second = save(db, store, embedder, case, prior=first)
                rag, query, hits, ideal = retrieve(db, store, embedder, case, first, second)
                view = groups_for(int(hits[0].record.id), store=store, db=db, owner="fiction")
                linked = list(hits)
                for group in view.groups:
                    for member in (group.root, *group.updates):
                        if len(linked) < 2 and member.memory_id != int(hits[0].record.id):
                            row = store.get(member.memory_id)
                            linked.append(rag._memory_to_hit(
                                row, score=float(np.dot(row.embedding, query)), expansion=True))
                assert not view.partial and [h.record.id for h in ideal] == [
                    h.record.id for h in linked], (case.name, view)
                shadow = compare_visible(rag, store, db, query, hits)
                if case.together:
                    assert shadow["status"] == "already_visible_or_unscored", shadow
                elif not case.link:
                    assert shadow["status"] == "no_link", shadow
                elif shadow["status"] == "would_add":
                    assert shadow["candidate"] == int(ideal[-1].record.id)
                results = {"shadow": shadow}
                replies = {}
                for arm, selected in (("current", hits), ("reviewed", ideal), ("direct", linked)):
                    ids = [int(h.record.id) for h in selected]
                    block = rag.format_hits(selected, user_display_name="Mira")
                    if block not in replies and os.getenv("TG_MODE") != "selection":
                        messages = [
                            {"role": "system", "content": "You are Aiko chatting with Mira. "
                             "Answer in one or two sentences from what you remember. "
                             "Leave missing details open.\n" + block},
                            {"role": "user", "content": case.question},
                        ]
                        reply, usage = client.chat_json(
                            messages, model=args.model, format_json=False,
                            options={"temperature": 0, "num_predict": 128}, surface="recall_replay")
                        assert reply.strip() and usage.done_reason == "stop", (case.name, usage)
                        replies[block] = (usage.prompt_tokens, reply.strip())
                    results[arm] = (ids, replies.get(block))
                print(json.dumps(dict(case=case.name, expected=case.expected, **results)),
                      flush=True)


if __name__ == "__main__":
    run(replay, embedding=True)
