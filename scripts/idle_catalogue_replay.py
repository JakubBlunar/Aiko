"""Exercise discovery and ordinary alternatives using a disposable apartment."""
from contextlib import closing
import json

from app.core.conversation.public_works import WORKS
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import load_journal
from app.core.world.world_store import WorldStore
from scripts.cup_sketch_replay import composer
from scripts.idle_revision_replay import decide
from scripts.idle_shop_replay import inspiration, prepare
from scripts.overnight_replay import run

MUSIC = "I like ragtime and piano music."
LOOK = "see if a title in the offline catalogue catches my eye"
CASES = {
    "music": (MUSIC, LOOK),
    "art": ("I love looking at paintings.", LOOK),
    "garden": ("you like wandering in gardens",
               "check the credit of a catalogue title connected to my interests"),
    "bridge": ("you like drawing bridges",
               "look up the artist of a painting whose title reminds me of a favourite subject"),
    "detour": ("you like sketching", "explore an unfamiliar title outside painting"),
    "dislike": ("you dislike piano music", ""),
    "free": (MUSIC, ""),
    "rest": (MUSIC, "take a quiet break to stretch without looking at anything"),
    "other_taste": (MUSIC, ""),
    "withdrawn": (MUSIC, ""),
}


def trial(root, client, args, embeddings):
    for case, (taste, aim) in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prepare(world)
            worker, _ = composer(db, world, client, args.model, args.seed)
            worker._context_provider = inspiration(db, args.seed, taste, case)
            result, prompt = decide(worker, client, aim)
            offered = "browse_catalogue" in prompt
            assert offered == (case not in {"other_taste", "withdrawn", "dislike"}), case
            menu = [w.title for w in WORKS if w.description() in prompt]
            assert len(menu) == (2 if offered else 0)
            if case == "garden":
                assert "Garden at Sainte-Adresse" in menu
            if case == "bridge":
                assert "Bridge over a Pond of Water Lilies" in menu
            selected = result.get("key") == "browse_catalogue"
            if selected:
                assert not result.get("item_effect") and not result.get("pursuit_note_id")
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            journal = load_journal(db.kv_get)
            stamp = journal[-1].get("catalogue") if journal else None
            assert bool(stamp) == selected
            if stamp:
                assert stamp["work"]["title"] in prompt and stamp["work"]["url"]
            print(json.dumps({"case": case, "offered": offered, "key": result.get("key"),
                              "menu": menu, "seed": args.seed,
                              "selection": stamp and stamp["work"]["title"],
                              "revisit": stamp and stamp["revisit"]}), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
