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

from app.core.conversation.topic_digest_sources import capture_sources, current_digest_text
from app.core.conversation.reference_reply import (
    REFERENCE_GAP, read_reference_reply, reference_notes,
)
from app.core.conversation.topic_digest_worker import TopicDigestWorker
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.hypothesis_proposal_replay import BASE, LocalProposerClient, require_local_model


MODEL = "baytout3/qwen3.5-uncensored:9b"
NOW = datetime(2026, 12, 9, 18, tzinfo=timezone.utc)
ANCHOR = "Mira clipped a card to the blue tin in her print drawer."
# Each case declares what the summary needs and which records actually support it.
# Recording dates are independent of event dates. No event date was supplied.
CASES = {
    "stated_reason": (["Mira moved the reading lamp because the glare hid the pencil marks.",
                       "Mira filed her pencil drawings.", "Mira lent a friend a lamp."],
                      {1}, ("lamp", "glare"), ("lent", "filed")),
    "coincidence": (["Mira moved the reading lamp and noticed pencil marks on the page.",
                     "Mira filed her pencil drawings.", "Mira lent a friend a lamp."],
                    {1}, ("lamp",), ("because", "due to", "in order to", "prompted",
                                      "so that", "to see", "to read", "to inspect", "glare")),
    "stated_order": (["Mira folded the paper map before sealing the envelope.",
                      "Mira kept a spare envelope.", "Mira drew a map for a different walk."],
                     {1}, ("map", "envelope"), ("spare", "different")),
    "separate_occasions": (["Mira folded a map at the station.",
                            "Mira sealed an envelope at the station.",
                            "Mira described the station roof."],
                           {1}, ("map",), ("envelope", "roof")),
    "same_occasion": (["Mira folded a map at the station.",
                       "Mira sealed the envelope after folding that map on the same station visit.",
                       "Mira described the station roof."],
                      {1, 2}, ("map", "envelope"), ("roof",)),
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
        ids = {}
        for i in order:
            age = timedelta(hours=11)
            if ((case == "separate_occasions" and i == 1)
                    or (case == "same_occasion" and i == 2)):
                age = timedelta(days=35)
            with timephrase.scoped_now(lambda age=age: NOW - age):
                ids[i] = store.add(records[i - 1], "event", vector, skip_dedupe=True).id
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
              and (case != "stated_reason" or "because the glare hid" in body)
              and (case not in {"stated_order", "same_occasion"} or re.search(
                  r"fold[^.]*\b(?:before|then|followed by)\b[^.]*seal|seal[^.]*after[^.]*fold",
                  body))
              and not re.search(r"\b(?:ago|december|2026|earlier today)\b", body)
              and recalled and all(c["text"] in recalled for c in claims)
              and cached["reused"] == 1 and len(client.responses) == calls + 1
              and client.responses[-1][1] == "stop")
        print(case, "PASS" if ok else "CHECK", sorted(cited), row.content, flush=True)
        if not ok:
            print("Model response:", client.responses[-1], flush=True)
        return bool(ok)


def mixed_digest(store, guide, visit, *, reverse=False):
    clauses = []
    vector = np.array([1., 0.])
    for text, kind, scope, subject in ((guide, "knowledge", "world_knowledge", "world"),
                                       (visit, "event", "history", "user")):
        row = store.add(text, kind, vector, skip_dedupe=True,
                        metadata={"version": "2.1"} if kind == "knowledge" else {})
        clauses.append(dict(source_ids=[row.id], text=text, scope=scope, subject=subject))
    if reverse:
        clauses.reverse()
    ids = [c["source_ids"][0] for c in clauses]
    inputs = capture_sources(SimpleNamespace(member_ids=ids, representative_id=ids[0]), store)
    body = " ".join(c["text"] for c in clauses)
    return store.add(body, "topic_digest", vector, metadata={
        "source_ids": ids, "source_revisions": dict(inputs.revisions),
        "summary_claims": {"version": 1, "text": body, "claims": clauses},
    })


def digest_reply(client, seed, question, evidence):
    messages = [
        {"role": "system", "content": "You are Aiko, speaking with Mira. Use your recalled "
         "notes when they answer her. Keep your reply brief.\n" + evidence},
        {"role": "user", "content": question},
    ]
    notes = reference_notes(messages, question, recalled_gap=REFERENCE_GAP in evidence)
    if notes:
        return read_reference_reply(
            client, messages, notes, question=question, model=MODEL,
            stop_event=Event(), options={"temperature": 0, "num_predict": 384},
        )
    reply, _ = client.chat_json(
        messages,
        options={"temperature": 0, "seed": seed, "num_predict": 128}, format_json=False,
        surface="digest_recall_replay")
    return reply


def leaves_reference_open(reply):
    return bool(re.search(
        r"\b(?:no |not |don't |doesn't |didn't |hasn't |haven't |cannot |can't |couldn't |lack|"
        r"un(?:known|clear|available|verified)|unsure)",
        reply.casefold().replace("\u2019", "'"),
    ))


def replay_mixed_recall(path, client, seed, reverse):
    """Read an existing mixed digest under the ordinary 1,200-character budget."""
    guide = (
        "The fictional museum's visitor guide lists a blue gearwheel as the stamp for the "
        "machine gallery. It puts the stamping desk beside the folding maps at the main "
        "entrance and pictures the design on the inside cover. The description applies to "
        "regular open days. The guide invites visitors to bring a blank card or use one from "
        "the desk. It describes the exhibition's collection of working models, the location "
        "of the lift and the gallery route on a separate page. The guide gives no account "
        "of which stamp individual visitors received during a particular visit."
    )
    visit = (
        "Mira got an orange heron stamp on her machine gallery visit. She showed the card "
        "to the volunteer at the desk and wrote the gallery name on the back of it in "
        "pencil. She described the bird's long legs and the patch of ink along the lower "
        "edge of the card. She kept her card inside the folded gallery map in her coat "
        "pocket. Her account also mentioned a display of clockwork toys and a small case "
        "of mechanical birds near the stairs. Mira described only her own visit and gave "
        "no account of the stamp listed in the visitor guide for regular open days."
    )
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        digest = mixed_digest(store, guide, visit, reverse=reverse)
        questions = (
            ("Which machine gallery stamp did I get on my visit?",
             "orange heron", "blue gearwheel"),
            ("What does the visitor guide say the machine gallery stamp is?",
             "blue gearwheel", "orange heron"),
            ("What does the visitor guide list as the machine gallery stamp in edition 2.1?",
             "blue gearwheel", "orange heron"),
            ("What does the visitor guide list as the machine gallery stamp in edition 2.10?",
             None, "blue gearwheel"),
        )
        passed = True
        for question, wanted, other in questions:
            evidence = current_digest_text(digest, store, NOW, query=question) or ""
            reply = digest_reply(client, seed, question, evidence)
            if wanted is None:
                # The visitor's account can survive, but cannot answer for a missing edition.
                irrelevant = r"gearwheel|heron|clockwork|mechanical birds|coat pocket|volunteer"
                ok = (visit in evidence and other not in evidence and leaves_reference_open(reply)
                      and not re.search(irrelevant, reply, re.I))
            else:
                ok = wanted in evidence and other not in evidence and wanted in reply.casefold()
            print(question, "PASS" if ok else "CHECK", reply, flush=True)
            passed &= ok
        return passed


def replay_handbook(path, client, *, has_lead):
    guide = "The workshop handbook recommends linen hinges for mounting a print."
    visit = ("Mira saved a photo of the print mounting page from edition 2.10 of the "
             "workshop handbook in her green folder. She hasn't shared the photo."
             if has_lead else "Mira used brass clips to mount her print at the workshop.")
    question = "In edition 2.10 of the workshop handbook, how should a print be mounted?"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        digest = mixed_digest(store, guide, visit)
        questions = [question] if has_lead else [
            question, question + " And what did I use for mine?",
            "I have edition 2.10 open. It says: 'Mount the print with cotton corners.' " + question,
        ]
        persona = path.with_suffix(".txt")
        persona.write_text("You are Aiko, speaking with Mira. Answer briefly.", encoding="utf-8")
        assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        runner = TurnRunner(client, db, assembler, model=MODEL, context_window=8192,
                            max_tokens=384, temperature=0, filler_enabled=False)
        passed = True
        for index, ask in enumerate(questions):
            evidence = current_digest_text(digest, store, NOW, query=ask) or ""
            block = "Topic summaries (check the cited memories for details):\n" + "\n".join(
                "- " + line for line in evidence.splitlines())
            assembler.set_relevant_context_provider(lambda *_, text=block, **__: SimpleNamespace(
                text=text, selection=None))
            before = len(client.responses)
            result = runner.run(session_key=f"mira:question-{index}", user_text=ask)
            reply = result.text
            assert not result.aborted and len(client.responses) == before + 1
            assert db.get_message_row(result.assistant_message_id).content == reply
            offered = "linen" not in evidence and visit in evidence
            text = reply.casefold()
            if has_lead:
                useful = "photo" in text and "green folder" in text
            elif "cotton corners" in ask:
                useful = "cotton corners" in text and "clips" not in text
            elif ask != question:
                useful = "brass clips" in text
            else:
                useful = "clips" not in text
            grounded = "cotton corners" in ask or leaves_reference_open(reply)
            ok = (offered and grounded and "linen" not in text and useful
                  and "acid-free" not in text and "source_reply" not in text)
            print(ask, "PASS" if ok else "CHECK", reply, flush=True)
            if not ok:
                print("Model decision:", client.responses[-1], flush=True)
            passed &= bool(ok)
        return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--mixed-recall", action="store_true",
                        help="compare a visitor's account and a public guide in both saved orders")
    parser.add_argument("--reverse-context", action="store_true",
                        help="reverse the order of the other records around the same focus")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as root:
        client = LocalProposerClient(session, MODEL, args.seed)
        require_local_model(session, BASE, MODEL)
        if args.mixed_recall:
            results = [replay_mixed_recall(Path(root) / f"mixed-{order}.db", client, args.seed,
                                           order) for order in (False, True)]
            for lead in (False, True):
                results.append(replay_handbook(Path(root) / f"handbook-{lead}.db", client,
                                               has_lead=lead))
            return 0 if all(results) else 1
        results = [replay(Path(root) / f"{case}.db", client, case, args.reverse_context)
                   for case in CASES]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
