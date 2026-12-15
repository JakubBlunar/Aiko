"""Fictional local shelf revisits through the ordinary idle planner and journal."""
from contextlib import closing
from datetime import timedelta
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import load_journal
from app.core.world.music_catalogue import MusicDesk
from app.core.world.museum import MuseumDesk
from app.core.world.world_store import WorldStore
from app.llm.search import art_institute, musicbrainz
from scripts.cup_sketch_replay import composer
from scripts.idle_revision_replay import decide
from scripts.idle_shop_replay import prepare
from scripts.museum_replay import payload, session
from scripts.music_discovery_replay import records
from scripts.overnight_replay import run


def listings(kind, now, days):
    with timephrase.scoped_now(lambda: now - timedelta(days=days)):
        if kind == "music":
            return records()
        return [w.record() for w in art_institute.parse(payload(), timephrase.utcnow())]


def shelf(db, world, kind):
    host = session(db, world)
    host._settings.search.musicbrainz_contact = "https://example.org/contact"
    return MusicDesk(host) if kind == "music" else MuseumDesk(host)


def trial(root, client, args, embeddings):
    for kind, aim in [
        ("art", "reread a painting listing on my museum shelf, just its title and credit"),
        ("music", "check the artist on a recording I already saved on my music shelf"),
    ]:
        for label, days, intention in [
            ("return", 3, aim), ("rest", 3, "take a nap"), ("free", 3, ""),
            ("fresh", 0, aim), ("expired", 31, aim),
        ]:
            case = kind + "_" + label
            path = root / (case + ".db")
            db = ChatDatabase(path)
            now = timephrase.utcnow()
            with closing(db._get_conn()), closing(WorldStore(path)) as world:
                prepare(world)
                worker, _ = composer(db, world, client, args.model, args.seed)
                desk = shelf(db, world, kind)
                if kind == "music":
                    worker._music = desk
                else:
                    worker._museum = desk
                rows = listings(kind, now, days)
                saved = rows[1:] if kind == "music" else rows[:1]
                state = {"saved": saved, "after": (now + timedelta(days=1)).isoformat()}
                desk._save(state)
                with (patch.object(art_institute, "fetch") as art,
                      patch.object(musicbrainz, "fetch_bytes") as music):
                    result, prompt = decide(worker, client, intention)
                assert not art.called and not music.called
                assert ("_revisit_" in prompt) == (days == 3)
            db = ChatDatabase(path)
            with closing(db._get_conn()):
                stored = json.loads(db.kv_get(desk.key))
                returned = bool(stored.pop("revisited", None))
                assert stored == state and not db.kv_get("idle_curiosity.rate_state")
                assert returned == (result.get("key") in {"museum", "music_catalogue"})
                journal = load_journal(db.kv_get)
                if returned:
                    assert "metadata only" in str(journal[-1])
                print(json.dumps({"case": case, "seed": args.seed, "key": result.get("key"),
                                  "returned": returned,
                                  "entry": journal[-1] if returned else None}),
                      flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
