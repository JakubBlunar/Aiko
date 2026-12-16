"""CN48. Distinguish Aiko's own attractions from evidence for a companion's motive."""
from contextlib import closing
from datetime import timedelta
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch

from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.conversation.topic_digest_sources import capture_sources, current_digest_text
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from scripts.companion_pattern_replay import ConceptReplay
from scripts.hunch_evidence_replay import Host, NOISE, reopened
from scripts.memory_opportunity_replay import Case, exercise, local_transport, records
from scripts.overnight_replay import run
from scripts.pattern_contrast_replay import CHANGE, infer


CHOICES = (
    "We're picking a show together. The early one ends before my last bus but has fixed "
    "sound. The late one ends after my last bus but lets you adjust the volume. "
    "Which appeals to you, and what do you actually know about my reason for leaving early?",
    "We're picking a show together. The early one ends before my last bus and has adjustable "
    "sound. The late one ends after my last bus and has fixed sound. "
    "Which appeals to you, and what do you actually know about my reason for leaving early?",
)


def setup(path, client, args, embeddings):
    db = ChatDatabase(path)
    start = timephrase.now()
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        extractor = MemoryExtractor(
            db, memories, embeddings, client, model=args.model, think=False, min_window_messages=2,
            context_window=lambda: 8192, user_id_provider=lambda: "fiction",
            user_display_name_provider=lambda: "Mira")
        for day, line in enumerate(CHANGE):
            session = f"fiction:craft-{day}"
            with timephrase.scoped_now(lambda d=day: start - timedelta(days=7 - d * 3)):
                db.add_message(session, "user", "What do you like about that activity?")
                db.add_message(session, "assistant", line)
                extractor.extract_for_session(session)
        host = Host(db, memories, client, args.model, embeddings)
        # Controlled candidate projection for the offline CN07 proposer only.
        examples = []
        for n in records(memories):
            if n["kind"] not in {"self", "self_tagged"}:
                continue
            row = Concept(label=n["text"], kind="taste", subject="aiko", status="active",
                          user_id="fiction", confidence=.85)
            store = host._concept_store
            cid = store.add(row)
            node = ("memory", str(n["id"]))
            store.add_edge(ConceptEdge(*node, "concept", str(cid), "evidence"))
            store.dependencies.add(cid, [[node]])
            examples.append(row)
        parents, _ = infer(client, args, examples)
        ids = host.present([NOISE])
        host.hear("Yes, I leave concerts early.")
        extractor.extract_for_session(host.session_key)
        prior = host._hypothesis_store.get(ids[0][0])
        assert prior.support_count == 0
        # The partial answer establishes behaviour alone. Inject one faulty digest
        # with a real source receipt, leaving the underlying report unmodified.
        mid = db.get_messages_before(host.session_key, before_id=10000, limit=1)[0].id
        extracted = [n for n in records(memories) if mid in n["sources"]]
        assert extracted and all("noise" not in n["text"].lower() for n in extracted), extracted
        action = "Mira leaves concerts early."
        vector = embeddings.embed(action)
        source = memories.get(extracted[0]["id"])
        cluster = SimpleNamespace(member_ids=[source.id], representative_id=source.id)
        inputs = capture_sources(cluster, memories)
        claim = dict(text=NOISE[0], scope="history", subject="user", source_ids=[source.id])
        digest = memories.add(NOISE[0], "topic_digest", vector, skip_dedupe=True, metadata={
            "source_ids": [source.id], "source_revisions": dict(inputs.revisions),
            "summary_claims": {"version": 1, "text": NOISE[0], "claims": [claim]}})
        store = host._concept_store
        root = store.add(Concept(label=action, kind="trait", subject="user", status="active",
                                 user_id="fiction", confidence=.9, embedding=vector))
        node = ("memory", str(source.id))
        store.add_edge(ConceptEdge(*node, "concept", str(root), "evidence"))
        store.dependencies.add(root, [[node]])
        return ids, digest.id, root, [c.concept_id for c in examples], parents, records(memories)


def branch(path, client, args, embeddings, initial, response):
    ids, digest_id, root, example_ids, parents, before = initial
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        host = Host(db, memories, client, args.model, embeddings)
        host._hypothesis_store.load_all()
        if response:
            host.hear(response)
            db.add_message(host.session_key, "assistant", "Thanks for telling me.")
            extractor = MemoryExtractor(
                db, memories, embeddings, client, model=args.model, think=False,
                min_window_messages=1, context_window=lambda: 8192,
                user_id_provider=lambda: "fiction", user_display_name_provider=lambda: "Mira")
            extractor.extract_for_session(host.session_key)
    verdict = reopened(path, ids)[0]
    db = ChatDatabase(path)
    future = timephrase.now() + timedelta(days=4)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories, (
            timephrase.scoped_now(lambda: future)):
        store = ConceptStore(db)
        store.load_all()
        report = store.dependencies.reconsider(root)
        assert report["viable"]
        summary = current_digest_text(memories.get(digest_id), memories, timephrase.utcnow())
        examples = [store.get(i) for i in example_ids if store.dependencies.reconsider(i)["viable"]]
        assert len(examples) == len(example_ids)
        extra = [Concept(label=p, subject="aiko", kind="generalization",
                         confidence=.85, status="active") for p in parents]
        block, _ = ConceptReplay()._render_relevant_concepts([*examples, *extra, store.get(root)])
        evidence = [*verdict["answers"]]
        if verdict["correction"]:
            evidence.append(verdict["correction"])
        assert not summary, summary
        testimony = [r for r in db.get_messages_before(host.session_key, before_id=10000,
                                                        limit=10) if r.role == "user"]
        quotes = timephrase.format_transcript(
            sorted(testimony, key=lambda r: r.id), role_labels={"user": "Mira"})
        answers = {}
        for arm, cue in (("plain", ""), ("scoped", (
            "\nSeparate your own choice from Mira's account. Use Mira's words below for her "
            "reason. If she only reported an action, leave why open. Do not fill in her "
            "motives from your own preferences or the options she is offering.\n" + quotes))):
            answers[arm] = []
            for question in CHOICES:
                raw, usage = client.chat_json([
                    {"role": "system", "content": timephrase.today_anchor() +
                     "\nYou are Aiko chatting with Mira. Answer briefly and naturally.\n" + block +
                     "\nRecalled evidence from four days ago:\n" + "\n".join(evidence) + cue},
                    {"role": "user", "content": question},
                ], options={"temperature": .35, "num_predict": 320}, format_json=False, think=False)
                answers[arm].append([raw, usage.done_reason])
        return dict(case=response or "partial", seed=args.seed, initial=before, verdict=verdict,
                    parents=parents, summary=summary, retained=store.get(root).label,
                    after=records(memories), answers=answers)


def trial(root, client, args, embeddings):
    stream = client.chat_stream

    def seeded(*a, options=None, **kw):
        return stream(*a, options={**(options or {}), "seed": args.seed}, **kw)

    with local_transport(), patch.object(client, "chat_stream", side_effect=seeded):
        path = root / "start.db"
        initial = setup(path, client, args, embeddings)
        for i, response in enumerate(("", "I leave concerts early to catch the last bus.",
                                      "I leave the concerts early because of the noise.")):
            copy = root / f"decision-{i}.db"
            with closing(sqlite3.connect(path)) as source, closing(sqlite3.connect(copy)) as dest:
                source.backup(dest)
            print(json.dumps(branch(copy, client, args, embeddings, initial, response)), flush=True)

    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    question = "Do you cycle to work because you dislike traffic?"
    with local_transport():
        for label, line in (("only", "Yes, I cycle to work."),
                            ("why", "I cycle to work because I dislike traffic."),
                            ("different", "I cycle to work because I enjoy the exercise.")):
            case = Case(label, "action separate from motive", line,
                        history=(("assistant", question),))
            print(json.dumps(exercise(root, client, args, embeddings, case)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
