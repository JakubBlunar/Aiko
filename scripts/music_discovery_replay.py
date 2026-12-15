"""Exercise ordinary idle choices and chat with fictional, intercepted MusicBrainz data."""
from contextlib import closing
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.music_catalogue import MusicDesk, saved
from app.core.world.world_store import WorldStore
from app.llm.search import musicbrainz as mb
from scripts.cup_sketch_replay import composer
from scripts.idle_revision_replay import decide
from scripts.idle_shop_replay import inspiration, prepare
from scripts.museum_replay import session, view
from scripts.overnight_replay import run

TASTE = "I love improvisation in jazz."
LOOK = "find new jazz recordings in the online music catalogue"
IDLE = {
    "jazz": (TASTE, LOOK),
    "jazz_dislike": ("you dislike improvisation in jazz", LOOK),
    "jazz_stop": ("I no longer enjoy jazz.", LOOK),
    "scores": ("I love classical sonatas.", "look up classical compositions online"),
    "rest": (TASTE, "stretch on the mat and take a break from screens"),
    "free": (TASTE, ""),
    "keep": (TASTE, "save a promising music listing for later"),
    "pass": (TASTE, "set aside the music suggestions without keeping any"),
    "other_taste": (TASTE, LOOK),
    "withdrawn": (TASTE, LOOK),
}
RECORDING = "Could you recommend a recording from your saved listings?"
WORK = "Which composition would you pick from your saved listings?"
CHAT = {
    "credit": (RECORDING, "Who's the artist?"),
    "composition": (WORK, "Who composed it?"),
    "artist_only": (RECORDING, "Who composed it?"),
    "heard": (RECORDING, "Have you actually heard it?"),
    "sound": (WORK, "What does it sound like?"),
    "like": (RECORDING, "Did you like listening to it?"),
    "link": (RECORDING, "Where can I find it?"),
    "collision": ("Who composed Glass Steps?",),
    "empty": (RECORDING,),
    "heard_only": ("Could you recommend a recording you've actually heard?",),
    "named": ("Who composed the composition Glass Steps?",),
    "kept": ("Which recording did you keep?", "Did you listen to it?"),
    "recording_chain": (RECORDING, "Who's the artist?", "And who composed it?",
                        "Where can I find it?"),
    "work_chain": (WORK, "Who composed it?", "So where can I find it?"),
    "kept_chain": ("Which recording did you keep?", "Where can I find it?",
                   "And who’s the artist?"),
}


def payload(kind):
    row = dict(id="ab123456-abcd-4321-8123-123456789012", title="Glass Steps")
    if kind == "recording":
        row["artist-credit"] = [{"name": "Vale Trio"}]
    else:
        row["relations"] = [dict(type="composer", direction="backward",
                                 artist={"name": "Rowan Dew"})]
    return {kind + "s": [row]}


def records():
    return [mb.parse(payload(k), k, timephrase.utcnow())[0].record()
            for k in ("work", "recording")]


def idle(root, client, args):
    for case, (taste, aim) in IDLE.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prepare(world)
            worker, _ = composer(db, world, client, args.model, args.seed)
            worker._context_provider = inspiration(db, args.seed, taste, case)
            host = session(db, world)
            host._settings.search.musicbrainz_contact = "https://example.org/contact"
            desk = worker._music = MusicDesk(host)
            if case in {"keep", "pass"}:
                desk._save({"pending": records()[1:]})

            def intercept(url, *args, **kwargs):
                return json.dumps(payload(url.rstrip("/").split("/")[-1])).encode()

            with (patch("app.core.concepts.concept_view.concept_view_from",
                        return_value=view(taste)), patch.object(mb, "_next_request", 0),
                  patch.object(mb, "fetch_bytes", side_effect=intercept) as fetch):
                result, prompt = decide(worker, client, aim)
            offered = "music_recording_" in prompt or "music_work_" in prompt
            if case in {"other_taste", "withdrawn", "jazz_dislike", "jazz_stop"}:
                assert not offered and not fetch.called
            query = fetch.call_args.args[1]["query"] if fetch.called else None
            assert not query or query in {f'tag:"{tag}"' for tag in mb.TOPICS}
            decision = json.loads(client.responses[-1][0]).get("activity")
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            state = json.loads(db.kv_get(desk.key) or "{}")
            print(json.dumps(dict(case=case, seed=args.seed, choice=decision, key=result.get("key"),
                                  query=query, offered=offered,
                                  pending=len(state.get("pending", [])),
                                  kept=len(saved(db, "mira")))), flush=True)


def trial(root, client, args, embeddings):
    """No live settings, catalogue requests or personal memories."""
    idle(root, client, args)
    persona = root / "persona.txt"
    persona.write_text("You are Aiko. Talk naturally with {user_name}. Keep replies brief. "
                       "You enjoy jazz music.", encoding="utf-8")


    def post(url, *, json, **kwargs):
        payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
        return client._post_structured_chat(url, json=payload, **kwargs)

    for case, questions in CHAT.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            MusicDesk(session(db, None))._save({"saved": [] if case == "empty" else records()})
        db = ChatDatabase(path)
        key = "mira:" + case
        with closing(db._get_conn()), patch("app.llm.ollama_client.model_post", post):
            prompt = PromptAssembler(db, persona_path=persona, continuity_owner="mira")
            prompt.set_user_display_name_provider(lambda: "Mira")
            runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                max_tokens=192, temperature=0.6, filler_enabled=False)
            with patch.object(client, "chat_stream", wraps=client.chat_stream) as stream:
                replies = [runner.run(session_key=key, user_text=q).text for q in questions]
            stored = [row.content for row in db.get_messages(key, limit=2 * len(questions))
                      if row.role == "assistant"]
            print(json.dumps(dict(case=case, seed=args.seed, replies=replies,
                                  saved=stored == replies, calls=stream.call_count)), flush=True)



def main():
    run(trial)


if __name__ == "__main__":
    main()
