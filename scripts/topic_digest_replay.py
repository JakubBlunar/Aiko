"""Replay digest generation, storage and delayed recall on fictional topic clusters."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace

import numpy as np
import requests

from app.core.conversation.topic_digest_sources import current_digest_text
from app.core.conversation.topic_digest_worker import TopicDigestWorker
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.hypothesis_proposal_replay import BASE, LocalProposerClient, require_local_model


MODEL = "baytout3/qwen3.5-uncensored:9b"
NOW = datetime(2026, 12, 9, 18, tzinfo=timezone.utc)
ANCHOR = "Mira clipped a card to the blue tin in her print drawer."
# Each case declares what the summary needs and which records actually support it.
# All were recorded eleven hours earlier. No event date was supplied.
CASES = {
    "purpose": ([ANCHOR, "Mira said the card on her blue tin lists the ink mixes inside "
                 "so she can pick a mix without opening it.",
                 "Mira keeps a postcard in the same drawer."],
                {1, 2}, ("card", "ink"), ("postcard",)),
    "similar": ([ANCHOR, "Mira's flatmate clipped a list of ink mixes to a red tin at work.",
                 "Mira keeps a postcard in the same drawer."],
                {1}, ("card", "tin"), ("mix", "red", "postcard")),
    "repeat": ([ANCHOR, "Mira described the same card clipped to the same blue tin again.",
                "Mira found a loose paperclip at the bus stop."],
               {1}, ("card", "tin"), ("again", "bus")),
    "outcome": (["Mira switched her rehearsal recorder to a foam pad.",
                 "Mira listened back to the rehearsal take with the foam pad and heard "
                 "that the desk rattle was gone.", "Mira put a foam cover on a camera case."],
                {1, 2}, ("pad", "rattle"), ("camera", "so she could", "in order to")),
    "duration": (["Mira left a tile in the kiln for eleven hours.",
                  "Mira kept her tile sketches in a folder.", "Mira saw a tiled mural."],
                 {1}, ("kiln", "hour"), ("sketch", "mural")),
    "venue": (["Mira was told the stamp fair would be at Old Hall.",
               *[f"Mira described a stamp depicting {detail}." for detail in (
                   "a canal", "a bridge", "a ferry", "a wheel", "a lighthouse", "a bell",
                   "a gull", "a tram", "a mill", "a boat", "a buoy", "a lock", "a lamp",
                   "a heron")],
               "Mira corrected the stamp fair venue: the organizers moved it from Old Hall "
               "to Loom Hall."],
              {1, 16}, ("loom hall",), ("heron", "stamp depicting")),
}


def replay(db_path, client, case, reverse_context):
    records, expected_ids, required, unwanted = CASES[case]
    db = ChatDatabase(db_path)
    with closing(db._get_conn()), closing(MemoryStore(db_path)) as store:
        # Fixed embeddings keep the exercise on digestion, independent of clustering.
        vector = np.array([1., 0.], dtype=np.float32)
        order = list(range(1, len(records) + 1))
        if reverse_context:
            order[1:] = reversed(order[1:])
        with timephrase.scoped_now(lambda: NOW - timedelta(hours=11)):
            ids = {i: store.add(records[i - 1], "event", vector, skip_dedupe=True).id
                   for i in order}
        cluster = SimpleNamespace(cluster_id=1, representative_id=ids[1],
                                  size=len(ids), member_ids=list(ids.values()))
        worker = TopicDigestWorker(
            topic_graph=SimpleNamespace(persistent=True, topic_clusters=lambda: [cluster]),
            memory_store=store, ollama=client, chat_model=MODEL, cancel_event=Event(),
            embedder=SimpleNamespace(embed=lambda _: vector),
            agent_settings=SimpleNamespace(topic_digest_min_cluster_size=3),
            kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira",
        )
        calls = len(client.responses)
        with timephrase.scoped_now(lambda: NOW):
            run = worker.run()
        if not run["written"]:
            print(case, "no digest stored", run, client.responses[calls:], flush=True)
            return False
        row = store.get(worker.digest_for_cluster(1))
        claims = row.metadata["summary_claims"]["claims"]
        cited = {mid for claim in claims for mid in claim["source_ids"]}
        body = row.content.casefold()
        with timephrase.scoped_now(lambda: NOW + timedelta(days=14)):
            recalled = current_digest_text(row, store, timephrase.utcnow())
            cached = worker.run()
        ok = (cited == {ids[i] for i in expected_ids} and all(w in body for w in required)
              and not any(w in body for w in unwanted)
              and all(c["scope"] == "history" and c["subject"] == "user" for c in claims)
              and (case != "duration" or re.search(r"\b(?:eleven|11) hours?\b", body))
              and not re.search(r"\b(?:ago|december|2026|earlier today)\b", body)
              and recalled and all(c["text"] in recalled for c in claims)
              and cached["reused"] == 1 and len(client.responses) == calls + 1
              and client.responses[-1][1] == "stop")
        print(case, "PASS" if ok else "CHECK", sorted(cited),
              row.content if ok else client.responses[-1], flush=True)
        return bool(ok)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--reverse-context", action="store_true",
                        help="reverse the order of the other records around the same focus")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as root:
        client = LocalProposerClient(session, MODEL, args.seed)
        require_local_model(session, BASE, MODEL)
        results = [replay(Path(root) / f"{case}.db", client, case, args.reverse_context)
                   for case in CASES]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
