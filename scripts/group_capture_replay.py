"""Evaluate a compact link choice in the collector's existing call, only in replay."""
from contextlib import closing
from dataclasses import replace
import json
import os
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_relations import KINDS
from app.core.memory.memory_store import MemoryStore
from app.core.memory.plan_reports import STATUSES
from app.core.memory.typed_groups import groups_for
from scripts.memory_opportunity_replay import local_transport, trace
from scripts.overnight_replay import run
from scripts.typed_memory_replay import CASES, Case, save


FRESH = (
    Case("rescheduled", "I plan a fountain pen class on Saturday.",
         "I postponed the fountain pen class until June.", "changed_plan", "", "June"),
    Case("same_words", "I plan to finish the blue tile mural.",
         "I finished the blue tile tray.", "", "", "Tray only"),
    Case("actor", "I plan to finish the wooden stool.",
         "Mina finished the wooden stool.", "", "", "Mina only"),
    Case("changed", "I prefer the garden table.",
         "I now prefer the kitchen table instead of the garden table.",
         "changed_preference", "", "Kitchen"),
    Case("denial", "I plan to finish the quilt panel.",
         "I never finished the quilt panel.", "", "", "Not finished"),
    Case("new_context", "I prefer quiet music while reading.",
         "I prefer lively music while cleaning.", "different_context", "", "Cleaning only"),
    Case("competing", "I plan to submit the harbour poster.",
         "I submitted the harbour poster.", "reported_completed", "", "Poster only"),
)


def schema():
    link = {"type": "object", "properties": {
        "prior_memory_id": {"type": "integer"},
        "message_id": {"type": "integer"},
        "role": {"enum": sorted(STATUSES | KINDS)},
    }, "required": ["prior_memory_id", "message_id", "role"]}
    return {"type": "object", "properties": {
        "links": {"type": "array", "items": link},
        "memories": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
    }, "required": ["links", "memories"]}


GUIDE = """
In links choose which NEW user report updates one specific earlier ID.
Use an empty list for a different object, different actor, unclear identity
or no update. A shared word or similar activity is not enough. Rescheduling
is changed_plan. Starting is reported_action. For a preference in another
situation use different_context. Keep an exception as counterexample.
In memories give just the NEW facts. Never repeat the linkage as a memory.
"""


def attach(raw, source):
    """Expand only one complete, unambiguous citation. Leave admission to the worker."""
    data = json.loads(raw)
    links = data.get("links", [])
    if (len(links) != 1 or links[0].get("message_id") != source.id
            or type(links[0].get("prior_memory_id")) is not int
            or links[0].get("role") not in STATUSES | KINDS):
        return raw
    link = links[0]
    citation = {"message_id": source.id, "quote": source.content}
    matches = [note for note in data["memories"] if note.get("evidence") == [citation]]
    if len(matches) != 1:
        return raw
    note = matches[0]
    if "contextual_relation" in note or "follow_through" in note:
        return raw
    key, label = (("follow_through", "status") if link["role"] in STATUSES
                  else ("contextual_relation", "relation"))
    note[key] = {"prior_memory_id": link["prior_memory_id"], label: link["role"],
                 "report": citation}
    return json.dumps(data)


def exercise(root, client, args, embedder):
    """Replay single updates and near misses in fresh stores. No production switch."""
    generate = client.chat_json
    ordinary = os.getenv("TG_MODE", "compact") == "ordinary"
    print(args.model, args.seed, flush=True)
    failures = []
    with local_transport():
        for case in (*CASES, *FRESH):
            path = root / (case.name + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                first = save(db, store, embedder, case)
                if case.name == "competing":
                    save(db, store, embedder, replace(case, initial="I plan a harbour exhibit."))
                key = "fiction:late"
                message = db.get_message_row(db.add_message(key, "user", case.update))
                last = db.add_message(key, "assistant", "Thanks for telling me.")
                worker = MemoryExtractor(
                    db, store, embedder, client, model=args.model, think=False,
                    min_window_messages=2, max_tokens=2048, context_window=lambda: 8192,
                    user_display_name_provider=lambda: "Mira", user_id_provider=lambda: "fiction")
                start = len(client.responses)

                def choose(messages, source=message, **kwargs):
                    if ordinary:
                        return generate(messages, **kwargs)
                    last = dict(messages[-1], content=messages[-1]["content"] + GUIDE)
                    kwargs["json_schema"] = schema()
                    raw, usage = generate([*messages[:-1], last], **kwargs)
                    return (attach(raw, source) if usage.done_reason == "stop" else raw), usage

                with patch.object(client, "chat_json", choose), trace(store) as (stats, proposals):
                    count = worker.extract_for_session(key)
                drafts = client.responses[start:]
                links = [json.loads(d).get("links") for d, end in drafts if end == "stop"]
                groups = groups_for(first.id, store=store, db=db, owner="fiction")
                notes = [(row.content, (row.metadata.get("follow_through")
                                        or row.metadata.get("contextual_relation") or {})
                          .get("prior_memory_id"))
                         for row in store.list_recent(limit=10) if row.source_session == key]
                result = dict(case=case.name, expected=case.link, calls=len(drafts),
                              mode="ordinary" if ordinary else "compact", stages=stats,
                              proposals=proposals,
                              raw_notes=[json.loads(d).get("memories") for d, end in drafts
                                         if end == "stop" and not count],
                              finish=[end for _, end in drafts],
                              advanced=db.kv_get(worker._watermark_key(key)) == str(last),
                              links=links, written=count, notes=notes,
                              roles=[u.role for g in groups.groups for u in g.updates])
                print(json.dumps(result), flush=True)
                if (len(drafts) != 1 or not links or not result["advanced"]
                        or any(role != case.link for role in result["roles"])
                        or any(target is not None and (not case.link or target != first.id)
                               for _, target in notes)):
                    failures.append(case.name)
    assert not failures, failures


if __name__ == "__main__":
    run(exercise, embedding=True)
