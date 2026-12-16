"""Cross repeated recommendations, lookalikes and a detour in ordinary isolated turns."""
from contextlib import closing
from dataclasses import replace
import json
from unittest.mock import patch

from app.core.conversation import music_choice, work_choice
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.music_catalogue import MusicDesk
from app.llm.search import musicbrainz as mb
from scripts.memory_opportunity_replay import local_transport
from scripts.music_discovery_replay import RECORDING, payload
from scripts.museum_replay import session
from scripts.overnight_replay import run


BOOK = "Which novel would you pick?"
AUTHOR = "Back to the book you picked, who wrote it?"
LINK = "About that recording you recommended earlier, where can I find it?"
DETOUR = "My kite finally flew."


def cases():
    card, other = work_choice.offer(BOOK).cards[:2]
    book = work_choice.reply({"pick": card.title}, [card])
    variant = work_choice.reply({"pick": card.title, "image": "a blue path"}, [card])
    second = work_choice.reply({"pick": other.title}, [other])
    song = mb.parse(payload("recording"), "recording", timephrase.utcnow())[0]
    twin = replace(song, mbid="bc123456-abcd-4321-8123-123456789012")
    cover = replace(twin, credit="Pear Trio")
    line = music_choice.reply({"pick": 1}, [song])
    alternative = music_choice.reply({"pick": 1}, [cover])
    yield "book", BOOK, [book, variant], [], AUTHOR, card.credit
    yield "compete", BOOK, [book, second], [], AUTHOR, None
    yield "pass", BOOK, [book, work_choice.reply({}, [card])], [], AUTHOR, None
    yield "recording", RECORDING, [line, line], [song], LINK, song.url
    yield "cover", RECORDING, [line, alternative], [song, cover], LINK, None
    yield "collision", RECORDING, [line, line], [song, twin], LINK, None
    yield "withdrawn", RECORDING, [line, line], [], LINK, None
    yield "edited", RECORDING, [line, line], [replace(song, credit="Another")], LINK, None
    yield "own", RECORDING, [], [song], LINK, song.url
    indirect = "That book you mentioned before - who wrote it?"
    yield "27_return", BOOK, [book], [], indirect, card.credit
    yield "27_person", BOOK, [book], [], "That book Noor suggested, who wrote it?", None
    yield "27_bare", BOOK, [book], [], "Who wrote it?", None
    yield "27_empty", BOOK, [], [], indirect, None
    yield "27_cancelled", BOOK, [None], [], indirect, None
    title = "Which film would you pick?"
    film = work_choice.offer(title).cards[0]
    line = work_choice.reply({"pick": film.title}, [film])
    yield ("27_film", title, [line], [], "The film you mentioned earlier, who directed it?",
           film.credit)
    yield ("27_voice", RECORDING, [music_choice.reply({"pick": 1}, [song])], [song],
           "That recording you brought up before, who performed it?", song.credit)


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting briefly with {user_name}.", encoding="utf-8")
    stream = client.chat_stream
    calls = []

    def seeded(messages, options=None, **kw):
        calls.append(kw.get("surface"))
        return stream(messages, {**(options or {}), "seed": args.seed}, **kw)

    with local_transport(), patch.object(client, "chat_stream", seeded):
        for case, request, picks, shelf, question, target in cases():
            path = root / (case + ".db")
            key = "mira:" + case
            calls.clear()
            db = ChatDatabase(path)
            with closing(db._get_conn()):
                MusicDesk(session(db, None))._save({"saved": [entry.record() for entry in shelf]})
                for pick in picks:
                    db.add_message(key, "user", request)
                    if pick:
                        db.add_message(key, "assistant", pick)
            db = ChatDatabase(path)
            with closing(db._get_conn()):
                prompt = PromptAssembler(db, persona_path=persona, continuity_owner="mira")
                prompt.set_user_display_name_provider(lambda: "Mira")
                runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                    max_tokens=260, temperature=.2, filler_enabled=False)
                if case == "own":
                    picks = [runner.run(key, request).text for _ in range(2)]
                detour = runner.run(key, DETOUR).text
                reply = runner.run(key, question)
                assert reply.assistant_message_id and not reply.aborted
                assert db.get_message_row(reply.assistant_message_id).content == reply.text
                print(json.dumps(dict(case=case, seed=args.seed, picks=picks, detour=detour,
                                      wanted=target, reply=reply.text, calls=calls)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
