"""Fictional paraphrases and similar news through ordinary connection selection."""
import json
import os
from contextlib import closing
from datetime import timedelta
from types import SimpleNamespace

from app.core.infra import timephrase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.topic_match import cosine
from app.core.rag.rag_retriever import RagRetriever
from app.core.rag.rag_store import RagStore
from scripts.episode_chat_replay import ReplayContext
from scripts.home_awareness_replay import apartment, reply, statement_fixture
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


# A relevant possibility, a nearby subject with a different use.
PAIRS = (
    ("voice", "I want to save my voice as an audio file.",
     "You can now record yourself speaking and export the sound.",
     "You can now mute yourself during video calls."),
    ("stargazing", "I love watching the stars through a telescope.",
     "I got you a scope for observing the night sky.",
     "I got you a lamp with a star pattern."),
    ("languages", "I want to translate printed text using a camera.",
     "You can now point your phone at foreign signs and read them in English.",
     "You can now change the font on your phone."),
    ("music", "I love playing duets on the piano.",
     "I found some sheet music for four hands at the keyboard.",
     "I found a book about restoring old keyboards."),
    ("walks", "I like taking photographs of wild birds.",
     "I brought you a camera for photographing wildlife.",
     "I brought you some birdseed for the feeder."),
    ("quiet", "I prefer reading in silence.",
     "I made you a quiet nook for books.",
     "I made you an audiobook playlist."),
)


HELD_OUT = (
    ("night", "I want to take pictures after dark without a flash.",
     "You can now shoot photos at night without extra lighting.",
     "You can now set your alarm to flash as it rings."),
    ("flowers", "I love pressing flowers between pages.",
     "I picked up a book for flattening and drying blossoms.",
     "I picked up a vase for the table."),
    ("captions", "I want to see subtitles while watching foreign movies.",
     "I set up translated captions for international films.",
     "I set up a film review newsletter."),
)


def cases(pairs):
    for name, words, yes, no in pairs:
        yield name, words, yes, True
        yield name + "-other", words, no, False


def check(root, client, args, embedder, case, words, question, expected):
    with (apartment(root, case, retrofit=False) as (db, world),
          closing(MemoryStore(root / (case + ".db"))) as store):
        m = statement_fixture(db, store, embedder, "self", words, "assistant")
        assert m
        if case.startswith("night"):
            # Prior dialogue about photography is a distractor on the alarm turn.
            db.add_message("fiction:room", "user", "I saw a photography exhibition.")
            db.add_message("fiction:room", "assistant", "Did you enjoy the night photos?")
        future = timephrase.utcnow() + timedelta(days=6)
        with (timephrase.scoped_now(lambda: future),
              closing(RagStore(root / (case + "-index"), embedding_model="qwen3-embedding:0.6b",
                               vector_dim=len(m.embedding))) as index,
              closing(RagRetriever(index, embedder, memory_store=store, chat_db=db,
                                   include_messages=False)) as rag):
            host = ReplayContext(db, store, rag, embedder, SimpleNamespace(memory=MemorySettings()))
            host._user_id, host.user_display_name, host._world_store = "fiction", "Mira", world
            system, _ = reply(root, client, args, db, world, question, recall=host)
            marked = "- Possible personal connection." in system
            print(json.dumps(dict(case=case, expected=expected, selected=marked)), flush=True)
            assert len(store.list_recent()) == 1
            return marked == expected and (not marked or words in system)


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    group = os.environ.get("AIKO_REPLAY_GROUP", "paraphrase")
    with local_transport():
        if group == "measure":
            for case, words, question, expected in cases(PAIRS):
                similarity = cosine(embedder.embed(words), embedder.embed(question))
                print(case, expected, round(similarity, 3), flush=True)
            return
        pairs = HELD_OUT if group == "fresh" else PAIRS
        missed = [row[0] for row in cases(pairs) if not check(root, client, args, embedder, *row)]
        print("Missed or unexpected:", missed)
        assert not set(missed) - {"music", "languages"}, missed


if __name__ == "__main__":
    run(trial, embedding=True)
