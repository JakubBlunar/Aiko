"""Replay a fictional print across quiet time, a restart and an optional return."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import random

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.pursuit_notes import PursuitNoteWriter
from app.core.world.home_prints import DRYING_TIME, print_rack_view
from app.core.world.idle_activity_worker import IdleAwayActivityWorker
from app.core.world.world_store import WorldStore


def replay_print(root, seed, embedder, client=None, model=None):
    path = root / "print.db"
    db = ChatDatabase(path)
    moment = datetime(2026, 11, 12, 8, tzinfo=timezone.utc)

    def idle(world):
        return IdleAwayActivityWorker(
            world_store=world, kv_get=db.kv_get, kv_set=db.kv_set,
            user_display_name_provider=lambda: "Mira", rng=random.Random(seed),
            cooldown_seconds=0, pursuit_notes=PursuitNoteWriter(memory, embedder),
        )

    with (closing(db._get_conn()), closing(MemoryStore(path)) as memory,
          timephrase.scoped_now(lambda: moment)):
        with closing(WorldStore(path)) as world:
            world.seed_default()
            world.ensure_home_sketchbook()
            desk = world.get_location("desk").id
            rack = world.find_item("print drying rack").id
            token = next(row["token"] for row in world.available_home_actions()["actions"]
                         if row["action"] == "new_sketch")
            world.perform_home_action(token, relocate=True, drawing={
                "title": "Heron on the pier", "strokes": [{"points": [[18, 30], [44, 27]]}]})
            moment += timedelta(hours=1)
            worker = idle(world)
            worker.force_activity("home_hang_print")
            hung = worker.run()
            assert hung.get("key") == "home_hang_print" and hung.get("pursuit_note_id"), hung
            hung_at = moment
        with closing(WorldStore(path)) as world:
            assert not world.ensure_home_sketchbook()
            worker = idle(world)
            moment = hung_at + DRYING_TIME - timedelta(seconds=1)
            assert print_rack_view(world.get_item(rack))["stage"] == "wet"
            assert "home_sign_print" not in worker._build_candidates("Mira", moment).candidates
            elsewhere = world.add_scene(name="Fictional studio")
            world.set_state(location_id=world.get_location("here", scene_id=elsewhere.id).id)
            moment += timedelta(hours=3)
            assert "home_sign_print" not in worker._build_candidates("Mira", moment).candidates
            worker.force_activity("wander")
            assert worker.run().get("key") == "wander"
            assert not any(row.metadata.get("topic") == "home_sign_print"
                           for row in memory.list_recent())
            view = print_rack_view(world.get_item(rack))
            assert view["stage"] == "dry_unsigned" and view["latest"]["signed_at"] is None
            world.set_state(location_id=desk)
            snap = worker._build_candidates("Mira", moment)
            assert {"wander", "home_sign_print"} <= snap.candidates.keys()
            choice = None
            proposed = None
            if client is not None:
                worker._ollama, worker._model = client, model
                before = len(client.responses)
                plan = worker._compose_plan_llm("Mira", snap.locations, snap.items)
                assert len(client.responses) == before + 1
                assert "home_sign_print_" in client.last_prompt
                proposed = json.loads(client.responses[-1][0])
                choice = plan.key if plan else "fallback"
                worker._ollama = None
            worker.force_activity("home_sign_print")
            signed = worker.run()
            assert signed.get("key") == "home_sign_print" and signed.get("pursuit_note_id"), signed
            notes = [memory.get(result["pursuit_note_id"]) for result in (hung, signed)]
            assert "signed" not in notes[0].content and "signed" in notes[1].content
            assert all("Heron on the pier" in note.content for note in notes)
            view = print_rack_view(world.get_item(rack))
            assert view["stage"] == "signed" and view["latest"]["signed_at"] == moment.isoformat()
            return {"early_return": "wet", "afternoon_elsewhere": "dry_unsigned",
                    "model_choice_on_return": choice, "model_proposal": proposed,
                    "controlled_return": view["stage"],
                    "memories": [note.content for note in notes]}
