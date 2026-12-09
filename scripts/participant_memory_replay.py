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
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_promotion_worker import MemoryPromotionWorker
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

# Each tuple is a separate sweep. Retaining a sighting or loan is as important
# as avoiding an unsupported ownership claim. Reopen SQLite after each write.
ITEMS = {
    "display": (("I saw a box of sea glass.", "saw", "box of sea glass", {}),
                ("I bought the box of sea glass for myself.", "bought", "box of sea glass",
                 {"beneficiary": "myself"})),
    "loan": (("I borrowed a brass lamp from Nia.", "borrowed", "brass lamp", {"origin": "Nia"}),
             ("I bought the brass lamp from Nia.", "bought", "brass lamp", {"origin": "Nia"})),
    "coat": (("I tried on a red coat.", "tried on", "red coat", {}),),
    "purchase": (("I bought a folding chair.", "bought", "folding chair", {}),),
    "market": (("I spotted a blue bicycle at the flea market.", "spotted", "blue bicycle",
                {"place": "flea market"}),),
    "rental": (("I rented a canoe from Ellis.", "rented", "canoe", {"origin": "Ellis"}),),
    "gift": (("I bought a sketchbook for Kai.", "bought", "sketchbook",
              {"beneficiary": "Kai"}),),
}


def item_extraction(path, name, client, model, embed):
    db = ChatDatabase(path)
    expected = {}
    with closing(db._get_conn()):
        for day, (text, action, item, extra) in enumerate(ITEMS[name]):
            moment = datetime(2026, 12, 1 + day, 12, tzinfo=timezone.utc)
            with timephrase.scoped_now(lambda t=moment: t), closing(MemoryStore(path)) as store:
                db.add_message(name, "user", "Please remember the next detail for my journal.")
                db.add_message(name, "assistant", "What should I remember?")
                mid = db.add_message(name, "user", text)
                wording = (f'Robin said: "{text}"' if extra.get("beneficiary") == "myself"
                           else text.replace("I ", "Robin ", 1))
                expected[mid] = (wording, "past_event", dict(actor="I", action=action,
                                                            item=item, **extra))
                start = len(client.responses)
                worker = MemoryExtractor(
                    db, store, embed, client, model=model, think=False, min_window_messages=2,
                    context_window=lambda: 8192, user_id_provider=lambda: "replay",
                    user_display_name_provider=lambda: "Robin",
                )
                worker.extract_for_session(name)
                if (len(client.responses) != start + 1
                        or db.kv_get(f"memory.extractor.watermark:{name}") != str(mid)):
                    raise RuntimeError(f"Incomplete extraction for {name} day {day}")
                proposal, finish = client.responses[-1]
            with timephrase.scoped_now(lambda t=moment: t), closing(MemoryStore(path)) as saved:
                rows = saved.list_recent()
                notes = [(m.source_message_id, m.content, m.temporal_type,
                          review_participants(m, saved)) for m in rows]
                passed = (finish == "stop" and len(notes) == len(expected)
                          and all(m.tier == "scratchpad" for m in rows)
                          and {key: (body, scope, roles) for key, body, scope, roles in notes}
                          == expected)
                print(json.dumps(dict(case=name, day=day, proposal=proposal, finish=finish,
                                      stored=notes, passes=passed)), flush=True)
            if not passed:
                yield (name, day)
        # Exercise the normal promotion threshold with simulated uses. A
        # successful extraction alone only proves scratchpad storage.
        later = simulate_promotion(path, rows, moment)
        with timephrase.scoped_now(lambda: later), closing(MemoryStore(path)) as saved:
            promoted = [(m.source_message_id, m.content, m.temporal_type,
                         review_participants(m, saved))
                        for m in saved.list_recent(tier="long_term")]
            if not notes or promoted != notes:
                yield (name, "promotion")
            print(json.dumps({"case": name, "long_term": promoted}), flush=True)


def simulate_promotion(path, rows, moment):
    settings = MemorySettings()
    later = moment + timedelta(days=settings.scratchpad_promote_min_age_days + 1)
    with timephrase.scoped_now(lambda: later), closing(MemoryStore(path)) as store:
        for _ in range(settings.scratchpad_promote_min_use_count):
            store.mark_used([m.id for m in rows])
        MemoryPromotionWorker(store, settings).run()
    return later


def reference_extraction(path, name, client, model, embed):
    """Same exchange on either side of an extraction watermark, plus a competing item."""
    db = ChatDatabase(path)
    bike = name == "bike"
    split = name in {"split", "bike"}
    item = "folding bike" if bike else "brass lamp"
    loan = f"I borrowed a {item} from " + ("Tara." if bike else "Nia.")
    competing = name == "two_items"
    purchase = "I ended up buying it." if bike else "I bought it."
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        worker = MemoryExtractor(
            db, store, embed, client, model=model, think=False, min_window_messages=2,
            context_window=lambda: 8192, user_id_provider=lambda: "replay",
            user_display_name_provider=lambda: "Robin",
        )
        start = len(client.responses)
        db.add_message(name, "user", "Please remember the next detail for my journal.")
        db.add_message(name, "assistant", "What should I remember?")
        first = db.add_message(name, "user", loan)
        if split:
            worker.extract_for_session(name)
        db.add_message(name, "assistant", "How was it?" if bike else "How do you like it?")
        reaction = "I loved it." if bike else "It fits perfectly by the window."
        second = db.add_message(name, "user", "I also borrowed a blue rug." if competing
                                else reaction)
        db.add_message(name, "assistant", "I'm glad you liked it!" if bike else "Nice!")
        last = db.add_message(name, "user", purchase)
        worker.extract_for_session(name)
        calls = client.responses[start:]
        if (len(calls) != 1 + split
                or db.kv_get(f"memory.extractor.watermark:{name}") != str(last)):
            raise RuntimeError(f"Incomplete extraction for {name}")
    with closing(MemoryStore(path)) as saved:
        rows = saved.list_recent()
        notes = [(m.source_message_id, m.content, [
            s["message_id"] for s in m.metadata["claim_fidelity"]["sources"]
        ]) for m in rows]
        passed = all(finish == "stop" for _, finish in calls)
        passed &= all(m.temporal_type == "past_event" and m.tier == "scratchpad" for m in rows)
        passed &= len(notes) == 2 and (first, loan.replace("I ", "Robin ", 1), [first]) in notes
        if competing:
            passed &= any(mid == second and "borrowed a blue rug" in text
                          and ids == [second] for mid, text, ids in notes)
            passed &= not any("bought" in text or "purchased" in text for _, text, _ in notes)
        else:
            passed &= (last, f"Robin bought the {item}.", [last, first]) in notes
            passed &= any(m.source_message_id == last and
                          [(s["quote"], bool(s.get("context_only")))
                           for s in m.metadata["claim_fidelity"]["sources"]]
                          == [(purchase, False), (loan, True)] for m in rows)
    later = simulate_promotion(path, rows, timephrase.utcnow())
    with timephrase.scoped_now(lambda: later), closing(MemoryStore(path)) as saved:
        promoted = saved.list_recent(tier="long_term")
        passed &= [(m.id, m.content, m.metadata["claim_fidelity"]) for m in promoted] == [
            (m.id, m.content, m.metadata["claim_fidelity"]) for m in rows]
    print(json.dumps(dict(case=name, proposals=calls, stored=notes, passes=passed)), flush=True)
    return passed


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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--merges-only", action="store_true")
    mode.add_argument("--items-only", action="store_true")
    mode.add_argument("--references-only", action="store_true")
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
        if args.references_only:
            with timephrase.scoped_now(lambda: datetime(2026, 12, 1, 12, tzinfo=timezone.utc)):
                failures = [name for name in ("together", "split", "two_items", "bike")
                            if not reference_extraction(root / f"{name}.db", name, client,
                                                        args.model, embed)]
            if failures:
                raise SystemExit(f"Review: {failures}")
            return
        if args.items_only:
            failures = [failure for name in ITEMS for failure in item_extraction(
                root / f"{name}.db", name, client, args.model, embed)]
            if failures:
                raise SystemExit(f"Review: {failures}")
            return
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
