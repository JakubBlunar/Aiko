"""CN78. Short fictional session tails through the ordinary idle summary trigger."""
from contextlib import closing, contextmanager
import json

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.summary_worker import SummaryWorker
from scripts.memory_opportunity_replay import KEY, local_transport, records, trace
from scripts.overnight_replay import run


CASES = (
    ("move", "Correction: my weekly orchestra rehearsal moved from Birch Hall to Pine Hall."),
    ("bye", "Goodnight, see you soon."),
    ("withdraw", "For all our lessons, please send me a lavender card. Actually, scratch that."
                 " I don't want a card."),
    ("delete", "For all our lessons, please send me a lavender card."),
    ("swap", "Actually, the regular pottery class meets on Saturday instead of Tuesday."),
)


@contextmanager
def workers(path, client, args, embedder):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        extractor = MemoryExtractor(
            db, store, embedder, client, model=args.model, think=False, max_tokens=2048,
            context_window=lambda: 8192, user_display_name_provider=lambda: "Mira",
            user_id_provider=lambda: "fiction")
        summary = SummaryWorker(db, client, model=args.model, is_busy=lambda: False,
                                memory_extractor=extractor, context_window=lambda: 8192)
        yield db, store, summary, extractor


def pair(db, line, reply):
    return [db.add_message(KEY, "user", line), db.add_message(KEY, "assistant", reply)]


def exercise(path, client, args, embedder, name, line):
    begin = len(client.responses)
    with workers(path, client, args, embedder) as (db, store, summary, extractor):
        ids = pair(db, line, "Okay.")
        assert not summary._maybe_summarize(KEY)
        assert not extractor.extract_for_session(KEY)
        assert not db.kv_get(extractor._watermark_key(KEY))
        if name == "delete":
            assert db.delete_message_rows(KEY, ids) == ids
        db.add_message("fiction:other", "user", "I'm trying a new keyboard.")
        assert not summary._maybe_summarize("fiction:other")
        assert len(client.responses) == begin
    with workers(path, client, args, embedder) as (db, store, summary, extractor):
        assert not summary._maybe_summarize(KEY)
        if name == "delete":
            pair(db, "Hi again.", "Hi!")
        pair(db, "I sat down.", "Comfortable?")
        through = pair(db, "Yes, thanks.", "Good.")[1]
        with trace(store) as (stats, proposals):
            assert summary._maybe_summarize(KEY)
        assert db.kv_get(extractor._watermark_key(KEY)) == str(through)
        final = records(store)
        summary_text = db.get_latest_summary(KEY).summary
        if name == "delete":
            assert "lavender" not in (summary_text + str(final) + str(proposals)).lower()
    calls = len(client.responses) - begin
    with workers(path, client, args, embedder) as (db, store, summary, extractor):
        assert not summary._maybe_summarize(KEY)
        assert not extractor.extract_for_session(KEY)
        assert records(store) == final
        assert len(client.responses) - begin == calls
    return dict(case=name, seed=args.seed, calls=calls, stored=final, proposals=proposals,
                summary=summary_text, stats=stats, batch=client.responses[-1][0])


def trial(root, client, args, embedder):
    """Stop, switch sessions, restart and add just enough material for normal work."""
    with local_transport():
        for name, line in CASES:
            result = exercise(root / (name + ".db"), client, args, embedder, name, line)
            print(json.dumps(result), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
