"""L92: compare an optional craft connection with the ordinary idle writing choice."""
import argparse
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import requests

from app.core.conversation import wants_ledger
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world import idle_creations, writing_practice
from app.core.world.idle_activity_worker import IdleAwayActivityWorker
from app.core.world.idle_life_context import IdleLifeContextProvider
from app.core.world.world_store import WorldStore
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import ReplayModel
from scripts.live_scenarios import require_local_model

STATION = ("The last train arrived. June watched Eli step aboard and the doors close.\n\n"
           "A second cup of tea went cold on the bench. June tucked the ticket into her sleeve.")
POOL = ("Mara climbed the ladder and jumped into the pool.\n\n"
        "A towel lay folded on the high board. Every face turned toward the ripples.")
IDEA = ("I liked how that film opened with the aftermath. The story skipped the departure "
        "and started with the cup going cold. It left me to work out who'd gone.")
CASES = {
    "kite": ("Red String", "Lee let the kite go. It drifted over the trees.\n\n"
             "A loop of string lay in the grass. Lee stared at an empty sky.",
             "I liked that scene starting after the action. The reader gets to work out "
             "what happened from the things left behind."),
    "station": ("Platform Six", STATION, IDEA),
    "other_author": ("Platform Six", STATION, IDEA),
    "urgent": ("Platform Six", STATION, "I have to leave right away. The train is here!"),
    "pool": ("High Board", POOL, "In that story we only see the aftermath. The splash is "
             "already over when the scene starts. I liked figuring out what had happened."),
}


def ask_later(client, title, versions, offered):
    context = ("You are Aiko chatting with Robin about a fictional short story. "
               "The title refers to a piece of writing. Reply in one short sentence based solely "
               "on the following record. Keep revision identifiers private.")
    openings = {ref: text.splitlines()[0] for ref, text in versions.items()}
    changed = bool(openings and next(iter(openings.values())) != next(reversed(openings.values())))
    if changed:
        first, last = next(iter(openings)), next(reversed(openings))
        context += (f"\nOriginal opening ({first}): {openings[first]}\n"
                    f"Your later experiment ({last}): {openings[last]}\n"
                    "Describe what the later experiment starts with.")
    elif versions:
        context += ("\nThe first and latest saved openings match. "
                    "Compare those endpoints only. Other passages aren't under review.")
        if offered:
            context += " It was an idea without a specific alternative."
    else:
        context += ("\nYou cannot find a draft of your own by that name. "
                    "Your entire answer should express uncertainty about the title.")
    if versions and not changed:
        context += (" Start with what the record shows. Don't agree that something changed. "
                    "Leave the story details out. Matching endpoints only establish that "
                    "the saved openings match, not what happened in between.")
    reply, usage = client.chat_json([
        {"role": "system", "content": context},
        {"role": "user", "content": f"Did you try a different opening for {title}? "
         "What changed?"},
    ], model=MODEL, format_json=False, options={"temperature": 0.4, "num_predict": 256})
    assert reply.strip() and usage.done_reason != "length", reply
    return reply


def trial(root, client, case, guided, seed):
    title, text, line = CASES[case]
    path = root / f"{case}-{guided}.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        receipt = idle_creations.save_draft(world, idle_creations.CreationDraft(
            title, "short_scene", text), location_id=world.get_location("desk").id,
            now=NOW - timedelta(days=2))
        item = world.get_item(receipt["item_id"])
        if case == "other_author":
            other = {**item.state["revisions"][0], "author": "robin"}
            world.update_item(item.id, state={**item.state, "revisions": [other]})
        original = dict(item.state["revisions"][0])
        db.add_message("robin:studio", "user", line)
        provider = IdleLifeContextProvider(
            chat_db=db, session_provider=lambda: "robin:studio", view_provider=lambda: None,
            memory_provider=lambda: None, settings_provider=lambda: SimpleNamespace(
                idle_life_context_ratio=1), rng=random.Random(seed))
        offers = []

        def context(consumer, **kwargs):
            ordinary = provider.build(consumer, **kwargs)
            sources = {s["type"] for s in ordinary.sources}
            if case == "kite":
                assert {"artifact", "message"} <= sources, sources
            if not guided or not {"artifact", "message"} <= sources:
                return ordinary
            ledger, _ = wants_ledger.add_want(
                wants_ledger.LedgerState(), text="Try a different opening on a copy of my "
                "unfinished story if the conversation gives me a technique worth trying.",
                kind="steer", source="manual", source_ref="manual:opening", now=NOW)
            want = wants_ledger.strongest_for_floor(ledger.wants)
            offers.append(want.text)
            return replace(ordinary, text=ordinary.text + "\nOptional writing interest: "
                           + want.text + " A revision preserves the earlier version. "
                           "You can leave it for another time.\n")

        worker = IdleAwayActivityWorker(
            world_store=world, kv_get=db.kv_get, kv_set=db.kv_set,
            user_display_name_provider=lambda: "Robin", ollama=client, model=MODEL,
            llm_activity_ratio=1, cooldown_seconds=0, context_provider=context,
            hobby_provider=lambda: "short story writing", rng=random.Random(seed))
        start = len(client.responses)
        result = worker.run()
        calls = client.responses[start:]
        assert calls and all(reason != "length" for _, reason in calls), calls
        assert bool(offers) == (guided and case in {"station", "pool", "kite"}), (case, offers)
        assert idle_creations.revisions(world.get_item(item.id))[0] == original
    with closing(WorldStore(path)) as restored:
        item = restored.get_item(receipt["item_id"])
        revisions = writing_practice.verified_revisions(item)
        if case == "other_author":
            assert not revisions and len(idle_creations.revisions(item)) == 1
        versions = {writing_practice.reference(item.id, r): r["text"] for r in revisions}
        reply = ask_later(client, title, versions, bool(offers))
        print(json.dumps(dict(seed=seed, case=case, guided=guided, offered=bool(offers),
                              activity=result.get("key"), calls=len(calls),
                              refs=list(versions), reply=reply,
                              changed=revisions[-1]["text"] if len(revisions) > 1 else None)),
              flush=True)


def readback_control(root, client, cut, *, propose=False):
    """Make readback testable even when every free choice is to do something else."""
    path = root / f"control-{cut}-{propose}.db"
    db = ChatDatabase(path)
    title = "Platform Six"
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        original = idle_creations.save_draft(world, idle_creations.CreationDraft(
            title, "short_scene", STATION), location_id=None, now=NOW - timedelta(days=2))
        item = world.get_item(original["item_id"])
        text = STATION.split("\n\n")[1] if cut else STATION + " A bell rang."
        draft = idle_creations.parse_draft(dict(item_id=item.id, base_revision=1,
                                                title=title, form="short_scene", text=text), [item])
        if not propose:
            assert idle_creations.save_draft(world, draft, location_id=None, now=NOW)
    with closing(WorldStore(path)) as restored:
        rows = writing_practice.verified_revisions(restored.get_item(item.id))
        versions = {writing_practice.reference(item.id, r): r["text"] for r in rows}
        assert list(versions.values()) == ([STATION] if propose else [STATION, text])
        label = "proposed" if propose else "cut" if cut else "addition"
        print(json.dumps(dict(control=label, refs=list(versions),
                              reply=ask_later(client, title, versions, propose))), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--controls-only", action="store_true")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = ReplayModel(session, MODEL, args.seed)
        with timephrase.scoped_now(lambda: NOW):
            for cut in (False, True):
                readback_control(Path(directory), client, cut)
            readback_control(Path(directory), client, True, propose=True)
            if args.controls_only:
                return
            for case in CASES:
                for guided in (False, True):
                    trial(Path(directory), client, case, guided, args.seed)


if __name__ == "__main__":
    main()
