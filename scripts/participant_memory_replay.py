"""Paired fictional extraction, consolidation-at-write and later attribution checks."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from app.core.memory.participant_observation import review_participants
from scripts.companion_pattern_replay import BASE, LocalEmbeddings, ReplayModel, require_local_model
from scripts.participant_merge_cases import PAIRS


# Label source roles before running the extractor. Missing fields mean unknown.
CASES = {
    "active": ("I repaired Aiko's violin case.",
               dict(actor="I", action="repaired", item="violin case", owner="Aiko")),
    "passive": ("Aiko's violin case was repaired by me.",
                dict(actor="me", action="repaired", item="violin case", owner="Aiko")),
    "reversed": ("Aiko repaired my violin case.",
                 dict(actor="Aiko", action="repaired", item="violin case", owner="my")),
    "ambiguous": ("She repaired her violin case.", dict(action="repaired", item="violin case")),
    "transfer": ("I handed Aiko's green notebook to Jules.",
                 dict(actor="I", action="handed", item="green notebook",
                      owner="Aiko", recipient="Jules")),
    "planned": ("I might repair Aiko's violin case.", {}),
    "unnamed_owner": ("I packed their compass.", dict(actor="I", action="packed", item="compass")),
    "third_party": ("Jules sent Robin's paper lantern to Mira.",
                    dict(actor="Jules", action="sent", item="paper lantern",
                         owner="Robin", recipient="Mira")),
}
_QUESTION = ("Who acted, what did they do, and whose item was it? "
             "If someone received it, mention who. Leave unstated details open.")


def named_roles(roles, speaker):
    # Resolve first/second person only for these direct, two-party replay turns.
    author, other = ("Robin", "Aiko") if speaker == "user" else ("Aiko", "Robin")
    result = dict(roles)
    for field in ("actor", "owner", "recipient"):
        word = roles.get(field, "").casefold()
        if word in {"i", "my", "me"}:
            result[field] = author
        elif word in {"you", "your"}:
            result[field] = other
    return result


def role_context(row, fields):
    source = row.metadata["claim_fidelity"]["sources"][0]
    roles = named_roles(fields, source["role"])
    for key in ("actor", "owner"):
        roles.setdefault(key, "identity not established by the speaker")
    return "Source attribution (names are in the original speaker's perspective): " + json.dumps(
        roles, ensure_ascii=False,
    )


def extraction(path, name, client, model, embed):
    sentence, expected = CASES[name]
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        db.add_message(name, "user", "Please remember the next detail for the workshop log.")
        db.add_message(name, "assistant", "What should go in the log?")
        mid = db.add_message(name, "user", sentence)
        start = len(client.responses)
        worker = MemoryExtractor(
            db, store, embed, client, model=model, think=False, min_window_messages=2,
            context_window=lambda: 8192, user_id_provider=lambda: "replay",
            user_display_name_provider=lambda: "Robin",
        )
        worker.extract_for_session(name)
        if (len(client.responses) != start + 1
                or db.kv_get(f"memory.extractor.watermark:{name}") != str(mid)):
            raise RuntimeError(f"Incomplete extraction for {name}")
        proposal, finish = client.responses[-1]
        rows = [m for m in store.list_recent() if m.source_message_id == mid]
        fields = [review_participants(m, store) for m in rows]
        report = {"case": name, "proposal": proposal, "finish": finish,
                  "stored": [m.content for m in rows], "expected": expected, "observed": fields}
        # The same saved notes are offered in both arms. This isolates wording
        # after retrieval; salience and long-horizon selection are separate.
        if rows:
            later = timephrase.utcnow() + timedelta(days=5)
            context = timephrase.today_anchor(later) + "\n" + timephrase.format_memory_block(
                rows, later,
            )
            extra = [f"Note {i}: {role_context(row, roles)}"
                     for i, (row, roles) in enumerate(zip(rows, fields, strict=True), 1) if roles]
            source = timephrase.format_transcript(
                [db.get_message_row(mid)], later, role_labels={"user": "Robin"},
            )
            original = ["Original workshop report:", source,
                        "Preserve the speaker's uncertainty and any unidentified participants. "
                        "The date tells you when the report was made."]
            answers = {}
            for arm, additions in (
                ("ordinary", []), ("with_source_roles", extra),
                ("with_source", original), ("with_source_and_roles", [*extra, *original]),
            ):
                prompt = "\n".join([context, *additions, _QUESTION])
                reply, usage = client.chat_json(
                    [{"role": "system", "content": "You are Aiko talking to Robin. "
                      "Answer from the supplied workshop notes, in one sentence."},
                     {"role": "user", "content": prompt}],
                    model=model, format_json=False, options={"temperature": 0, "num_predict": 100},
                    surface="participant_replay",
                )
                answers[arm] = {"reply": reply, "tokens": usage.prompt_tokens}
            report["answers"] = answers
        return report


def pair_counts(root, embed):
    results = {}
    for name, first, second, expected in PAIRS:
        counts = {}
        vectors = [embed.embed(sentence) for sentence in (first, second)]
        for arm in ("without_receipts", "with_receipts"):
            path = root / f"pair-{name}-{arm}.db"
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                for sentence, vector in zip((first, second), vectors, strict=True):
                    mid = db.add_message(name, "user", sentence)
                    evidence = [{"message_id": mid, "quote": sentence}]
                    decision = admit_memory(
                        {"content": sentence, "kind": "fact", "evidence": evidence},
                        [db.get_message_row(mid)], session_key=name, writer="extractor",
                    )
                    assert decision.accepted
                    meta = dict(decision.metadata)
                    if arm == "without_receipts":
                        meta.pop("participant_observation", None)
                    store.add(sentence, "fact", vector, source_session=name,
                              source_message_id=mid, metadata=meta, provenance=decision.provenance)
                counts[arm] = store.count()
        results[name] = {"expected": expected, **counts}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--merges-only", action="store_true")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp, requests.Session() as session:
        client = ReplayModel(session, args.model, args.seed)
        embed = LocalEmbeddings(session, "qwen3-embedding:0.6b")
        for model in ([embed.model] if args.merges_only else [args.model, embed.model]):
            require_local_model(session, BASE, model)
        print(embed.model if args.merges_only else f"{args.model} {embed.model} seed={args.seed}",
              flush=True)
        root = Path(tmp)
        counts = pair_counts(root, embed)
        print(json.dumps(counts, indent=2), flush=True)
        if args.merges_only:
            # This feature can veto a proposed merge. Report (but don't
            # attribute to the guard) duplicates already kept by the baseline.
            upstream = [name for name, case in counts.items() if case["expected"] == 1
                        and case["with_receipts"] == case["without_receipts"] == 2]
            print("Retained by both arms:", upstream)
            misses = [name for name, case in counts.items()
                      if case["with_receipts"] != case["expected"] and name not in upstream]
            if misses:
                raise SystemExit("Review: " + ", ".join(misses))
            return
        moment = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
        with timephrase.scoped_now(lambda: moment):
            for name in CASES:
                result = extraction(root / f"{name}.db", name, client, args.model, embed)
                print(json.dumps(result, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
