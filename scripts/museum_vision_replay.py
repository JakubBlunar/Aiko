"""Local museum viewing replay. Synthetic shapes share the same misleading title."""
from contextlib import closing
from datetime import timedelta
from io import BytesIO
import os
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.conversation.reference_answer import reference_answer
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.museum import MuseumDesk
from app.core.world.world_store import WorldStore
from app.llm.search import art_institute
from scripts.cup_sketch_replay import composer
from scripts.idle_shop_replay import inspiration, prepare
from scripts.museum_replay import TASTE, payload, session, view
from scripts.overnight_replay import run

LOOK = "open the museum image of Rain on a Window to see the painting for myself"
CASES = {
    "round": (LOOK, "red circle at left on blue"),
    "again": (LOOK, "independent second look, same image"),
    "new_image": (LOOK, "preserve the earlier note"),
    "leave": ("rest away from screens and stretch", "second look optional"),
    "angular": (LOOK, "blue triangle at right on yellow"),
    "unavailable": (LOOK, "listing only"),
    "disabled": (LOOK, "no image offer"),
    "pass": ("rest away from screens and stretch", "no visit"),
    "bold": (LOOK, "same red circle, strong colour is usually welcome"),
    "muted": (LOOK, "same red circle, strong colour is usually tiring"),
}


def picture(angular=False):
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (480, 320), "#f4cd25" if angular else "#1446ab")
    draw = ImageDraw.Draw(image)
    if angular:
        draw.polygon([(350, 28), (247, 264), (455, 264)], fill="#134dbe")
    else:
        draw.ellipse((26, 44, 242, 260), fill="#ea2421")
    out = BytesIO()
    image.save(out, format="JPEG")
    return out.getvalue()


def trial(root, client, args, embeddings):
    info = client._post_structured_chat(client.base_url + "/api/show",
                                        json={"model": args.model}, timeout=10).json()
    assert "vision" in info["capabilities"]
    for case, (aim, expected) in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prepare(world)
            worker, _ = composer(db, world, client, args.model, args.seed)
            taste = {
                "bold": "I tend to enjoy paintings with bold blocks of saturated color.",
                "muted": "I often find saturated colors tiring and prefer pale, muted paintings.",
            }.get(case, TASTE)
            worker._context_provider = inspiration(db, args.seed, taste, case)
            host = session(db, world)
            host._maintenance_client = client
            host._effective_worker_model = args.model
            host._settings.search.art_images_enabled = case != "disabled"
            desk = worker._museum = MuseumDesk(host)
            work = art_institute.parse(payload(), timephrase.utcnow())[0]
            desk._save({"saved": [work.record()]})
            worker._llm_activity_ratio = 1
            worker._episode_ratio = worker._in_progress_ratio = 0
            intention = SimpleNamespace(text=aim, satisfied=False, day="", beat_key="")
            raw = b"unavailable" if case == "unavailable" else picture(case == "angular")
            with (patch.object(art_institute, "fetch", return_value=raw) as fetch,
                  patch.object(art_institute, "search", return_value=[]),
                  patch.object(client, "show", return_value=info),
                  patch("app.core.concepts.concept_view.concept_view_from",
                        return_value=view(taste)),
                  patch.object(client, "chat_json", wraps=client.chat_json) as calls,
                  patch.object(worker, "_today_intention", return_value=intention)):
                revisiting = case in {"again", "leave", "new_image"}
                if revisiting:
                    before = timephrase.utcnow() - timedelta(days=8)
                    with timephrase.scoped_now(lambda before=before: before):
                        old = art_institute.parse(payload(), before)[0]
                        desk._save({"saved": [old.record()]})
                        assert desk.apply("art_view_71", worker._context_provider(), lambda: False)
                    calls.reset_mock()
                    fetch.reset_mock()
                    if case == "new_image":
                        fetch.return_value = picture(True)
                client.responses.clear()
                result = worker.run()
            choice = json.loads(client.responses[0][0]).get("activity")
            menu = calls.call_args_list[0].args[0][-1]["content"]
            if revisiting:
                assert "look again" in menu
            if case == "disabled":
                assert not fetch.called and "art_view_71" not in menu
            if calls.call_count == 2:
                prompt = calls.call_args.args[0][-1]
                assert prompt["images"] and work.title not in prompt["content"]
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            state = json.loads(db.kv_get(desk.key))
            reply = reference_answer("Have you seen Rain on a Window?", (), db, "mira", "s", 1)
            opinion = reference_answer("Did you like Rain on a Window?", (), db, "mira", "s", 2)
            if case in {"disabled", "unavailable"}:
                assert not state.get("views") and "listing" in reply.reply
            if revisiting:
                note, = state["views"]
                if case == "new_image":
                    assert "earlier" not in note
                check = "Has your impression of Rain on a Window changed?"
                opinion = reference_answer(check, (), db, "mira", "s", 3)
                assert opinion.reply
            print(json.dumps({"case": case, "choice": choice, "key": result.get("key"),
                              "expected": expected, "calls": calls.call_count,
                              "image": fetch.called, "reply": reply.reply,
                              "opinion": opinion.reply}), flush=True)


def main():
    with patch.dict(os.environ, {"NO_PROXY": "127.0.0.1"}):
        run(trial)


if __name__ == "__main__":
    main()
