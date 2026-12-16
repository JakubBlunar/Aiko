"""CN43. Count the roots of an extracted note across retellings and a second observation."""
from contextlib import closing
from datetime import timedelta
import json

from app.core.concepts.concept_evidence_lineage import resolve_support
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.worker_sources import receipt, transcript_packet
from scripts.memory_opportunity_replay import Case, KEY, exercise, local_transport
from scripts.overnight_replay import run


CASES = (
    ("lamp", "I prefer a reading lamp with a warm bulb.",
     "I picked a warm bulb for my reading lamp again."),
    ("route", "I prefer the riverside path for my walk home.",
     "I chose the riverside path for my walk home again."),
)


def observation(path, note_id, repeat, embeddings):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        concepts = ConceptStore(db)
        note = memories.get(note_id)
        vector = embeddings.embed(note.content)
        packet = transcript_packet([db.get_message_row(1)], session_key=KEY)
        diary = memories.add(note.content, "diary", vector, source_session=KEY,
                             metadata={"reflective_derivation": receipt(packet)},
                             temporal_type="past_event", skip_dedupe=True)
        digest = memories.add(note.content, "topic_digest", vector, skip_dedupe=True,
                              metadata={"source_ids": [note_id]})
        cid = concepts.add(Concept(label=note.content, kind="taste", subject="user",
                                   user_id="fiction", status="active"))
        counts = []
        for source, value in [("message", 1), ("memory", note_id),
                              ("memory", diary.id), ("memory", digest.id)]:
            concepts.add_edge(ConceptEdge(source, str(value), "concept", str(cid), "evidence"))
            counts.append(resolve_support(concepts, memories, None, cid)["known_support_groups"])
        future = timephrase.now() + timedelta(days=4)
        with timephrase.scoped_now(lambda: future):
            mid = db.add_message("fiction:again", "user", repeat)
            added = []
            for _ in range(2):
                new = memories.add(note.content, note.kind, vector, provenance="stated",
                                   source_session="fiction:again", source_message_id=mid)
                if new:
                    # A distinct attribution can also keep a separate memory. Admit
                    # that source explicitly rather than assuming a merge happened.
                    added.append(new.id)
                    concepts.add_edge(ConceptEdge("memory", str(new.id), "concept", str(cid),
                                                  "evidence"))
            assert len(added) <= 1, added
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        concepts = ConceptStore(db)
        concepts.load_all()
        after = resolve_support(concepts, memories, None, cid)
        assert counts == [1, 1, 1, 1] and after["known_support_groups"] == 2, after
        return dict(counts=counts, after=after, added=added, records=memories.count())


def trial(root, client, args, embeddings):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for label, line, repeat in CASES:
            case = Case(label, "explicit preference", line)
            data = exercise(root, client, args, embeddings, case, mode="collector")
            notes = data["stored"]
            result = observation(root / (label + ".db"), notes[0]["id"], repeat,
                                 embeddings) if notes else {}
            print(json.dumps(dict(case=label, seed=args.seed, notes=notes, reply=data["reply"],
                                  **result)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
