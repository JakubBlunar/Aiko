"""Replay delayed reports across persisted topic assignments. No live routing."""
from contextlib import closing
from datetime import timedelta
import json

from app.core.conversation.occasion_recall import COUNT, _relation
from app.core.conversation.occasion_review import compare_accounts, reported_account, review_pair
from app.core.conversation.topic_cluster_store import ClusterRow, TopicClusterStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_store import MemoryStore
from scripts.memory_opportunity_replay import local_transport
from scripts.occasion_link_replay import _judge
from scripts.overnight_replay import run


CASES = (
    ("brake", "On Tuesday the trolley brake slipped during unloading.",
     "How many times did the trolley brake slip?",
     "I ordered a new pad for Tuesday's trolley brake slip.", "same"),
    ("screen", "On Monday the lobby screen flickered at lunch.",
     "How many times did the lobby screen flicker?",
     "That same Monday flicker of the lobby screen delayed the presentation.", "same"),
    ("ticket", "The ticket printer jammed at the museum.",
     "How many times did the ticket printer jam?",
     "The ticket printer jammed again during rehearsal.", "distinct"),
    ("stall", "The delivery cart stalled at the crossing.",
     "How many times did the delivery cart stall?",
     "The delivery cart stalled a second time at the depot.", "distinct"),
    ("duplicate", "The porch light flashed at dawn.",
     "How many times did the porch light flash?",
     "The porch light flashed at dawn.", "unresolved"),
    ("uncertain", "The kitchen tap leaked at breakfast.",
     "How many times did the kitchen tap leak?",
     "I wonder whether the kitchen tap leaked again.", "unresolved"),
    ("other", "The garage door rattled during the storm.",
     "How many times did the garage door rattle?",
     "I checked the garage door. The garden gate rattled again.", "unresolved"),
    ("part", "The office clock stopped at noon.",
     "How many times did the office clock stop?",
     "I bought a second battery for the office clock.", "unresolved"),
)


def arrange(db, store, embedder, case):
    """Hold placement fixed to isolate occurrence reasoning from clustering."""
    _, first, _, later, _ = case
    now = timephrase.utcnow()
    assignments, clusters = {}, []
    for cid, (topic, age, statement) in enumerate((
        ("workshop", 32, first), ("errands", 2, later),
    ), 1):
        session = "fiction:" + topic
        with timephrase.scoped_now(lambda days=age: now - timedelta(days=days)):
            mid = db.add_message(session, "user", statement)
            claim = dict(content=statement, kind="event", temporal_type="past_event",
                         evidence=[dict(message_id=mid, quote=statement)])
            decision = admit_memory(claim, [db.get_message_row(mid)], session_key=session,
                                    writer="extractor")
            assert decision.accepted, decision
            vector = embedder.embed(statement)
            note = store.add(statement, "event", vector, source_message_id=mid,
                             source_session=session, temporal_type="past_event", skip_dedupe=True,
                             provenance=decision.provenance, metadata=decision.metadata)
            assignments[note.id] = cid
            clusters.append(ClusterRow(cid, topic, vector, 1))
    TopicClusterStore(db).replace_all(clusters, assignments)
    return tuple(assignments)


def read_pair(db, store, ids, owner="fiction"):
    _, assignments = TopicClusterStore(db).load_all()
    accounts = []
    for mid in ids:
        row = store.get(mid)
        topic = assignments.get(mid)
        if (row is None or topic is None or not owner or ":" in owner
                or not (row.source_session or "").startswith(owner + ":")
                or row.source_session.endswith(":noremember")):
            accounts.append(None)
        else:
            accounts.append(reported_account(row, topic, db))
    return tuple(accounts)


def baseline(question, accounts):
    match = COUNT.fullmatch(question)
    if not match or not all(accounts):
        return None
    first, later = accounts
    if first.topic_id == later.topic_id or first.message_id >= later.message_id:
        return None
    subject, verb = match.groups()
    role = _relation(subject, verb, first.statement, later.statement)
    return review_pair(first, later, role) if role else None


def invalidate(db, store, ids, review, index):
    source = store.get(ids[index])
    mid = source.source_message_id
    assert db.update_message_content(mid, "I may be mixing up those reports.")
    edited = compare_accounts(*read_pair(db, store, ids), review)
    assert edited["occasion_count"] is None and (not review or edited["review_stale"])
    assert db.delete_message_rows(source.source_session, [mid]) == [mid]
    deleted = compare_accounts(*read_pair(db, store, ids), review)
    assert deleted["account_count"] == 1 and deleted["occasion_count"] is None
    assert deleted["frequency_reply"] is None and (not review or deleted["review_stale"])


def exercise(root, client, args, embedder):
    """Compare the existing language check with a local, citation-checked review."""
    print(args.model, args.seed, flush=True)
    failures = []
    with local_transport():
        for case in CASES:
            name, _, question, _, expected = case
            path = root / (name + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                ids = arrange(db, store, embedder, case)
                pair = read_pair(db, store, ids)
                assert all(pair)
                direct = baseline(question, pair)
                proposal, detail = _judge(client, question, pair)
                explained, guided = _judge(client, question, pair, explain_fields=True)
                free, label = _judge(client, question, pair, explain_fields=True, open_label=True)
                results = {}
                for arm, review in (("language", direct), ("cited", proposal),
                                    ("guided", explained), ("open", free)):
                    result = compare_accounts(*read_pair(db, store, ids), review)
                    assert result["account_count"] == 2
                    results[arm] = result["relation"]
                    if review and review.relation != expected:
                        failures.append((name, arm))
                assert not any(store.get(mid).use_count for mid in ids)
                invalidate(db, store, ids, direct or proposal or explained or free, 1)
                print(json.dumps(dict(case=name, expected=expected, **results,
                                      model=detail["relation"], status=detail["status"],
                                      guided_model=guided["relation"],
                                      guided_status=guided["status"],
                                      open_model=label["relation"], open_status=label["status"],
                                      open_finish=label["finish"],
                                      guided_finish=guided["finish"],
                                      finish=detail["finish"], invalidated=True)), flush=True)
    assert not failures, failures


if __name__ == "__main__":
    run(exercise, embedding=True)
