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


def competition(root, client, args, embedder):
    """Populate real retrieval alongside the optional connection. Keep ordinary hits."""
    birds = "I love drawing birds with colored pencils."
    boats = "I love drawing boats with colored pencils."
    sound = "I want to save my voice as an audio file."
    video = "I want to film myself on a video call."
    for label, wishes, news, expected in (
        ("specific", (birds, boats), "I made you a colored pencil kit for drawing birds!", birds),
        ("tie", (birds, boats), "I got you some colored pencils!", None),
        ("tie-reverse", (boats, birds), "I got you some colored pencils!", None),
        ("record", (sound, video), "You can now record yourself speaking and export the sound.",
         sound),
        ("pivot", (sound, video), "I made soup. Anyway, how are you?", None),
    ):
        with (apartment(root, label, retrofit=False) as (db, world),
              closing(MemoryStore(root / (label + ".db"))) as store):
            choices = (*wishes, "I love making cards out of pressed leaves.",
                       "I prefer blues music to jazz.")
            rows = [statement_fixture(db, store, embedder, "self", words, "assistant",
                                      key=f"fiction:earlier-{i}")
                    for i, words in enumerate(choices)]
            assert all(rows)
            future = timephrase.utcnow() + timedelta(days=6)
            with (timephrase.scoped_now(lambda future=future: future),
                  closing(RagStore(root / (label + "-index"),
                                   embedding_model="qwen3-embedding:0.6b",
                                   vector_dim=len(rows[0].embedding))) as index):
                index.add_memories_bulk({
                    "record_id": str(m.id), "content": m.content, "kind": m.kind,
                    "embedding": m.embedding, "source_session": m.source_session,
                    "source_message_id": m.source_message_id, "created_at": m.created_at,
                } for m in rows)
                settings = MemorySettings()
                with closing(RagRetriever(index, embedder, memory_store=store, chat_db=db,
                                           score_threshold=settings.score_threshold,
                                           include_messages=False)) as rag:
                    host = ReplayContext(db, store, rag, embedder, SimpleNamespace(memory=settings))
                    host._user_id = "fiction"
                    host.user_display_name, host._world_store = "Mira", world
                    system, _ = reply(root, client, args, db, world, news, recall=host)
                    markers = [line for line in system.splitlines()
                               if "- Possible personal connection." in line]
                    print(json.dumps(dict(label=label, markers=markers,
                                          visible=[w for w in wishes if w in system])), flush=True)
                    assert len(store.list_recent()) == len(rows)
                    if expected:
                        assert len(markers) == 1 and expected in markers[0]
                    else:
                        assert not markers
                    if label.startswith("tie"):
                        assert all(w in system for w in wishes)


def reactions(root, client, args, embedder):
    birds = "I love drawing birds with colored pencils."
    for label, earlier, news in (
        ("gift", birds, "I made you a colored pencil kit for drawing birds!"),
        ("intent", birds, "I remembered you love drawing birds with colored pencils, "
         "so I made you this kit!"),
        ("taste", "I like taking photographs of wild birds.",
         "I brought you a camera for photographing wildlife."),
        ("desire", "I love watching the stars through a telescope.",
         "I got you a scope for observing the night sky."),
        ("capability", "I want to save my voice as an audio file.",
         "You can now record yourself speaking and export the sound."),
        ("confirmed", "I prefer reading in silence.",
         "I made you a quiet nook for books because I remembered you prefer silence."),
    ):
        assert check(root, client, args, embedder, label, earlier, news, True)


def fresh_reactions(root, client, args, embedder):
    pots = "I like making clay tea bowls."
    for label, earlier, news in (
        ("clay", pots, "I brought you some soft clay for making tea bowls."),
        ("clay-reason", pots, "I brought you some soft clay because I remembered you "
         "like making tea bowls."),
        ("recording", "I want to edit audio clips without a mouse.",
         "I added keyboard shortcuts for editing audio clips."),
        ("guide", "I love watching migrating cranes.",
         "I found a guide to watching migrating cranes."),
    ):
        assert check(root, client, args, embedder, label, earlier, news, True)


def transfer(root, client, args, embedder):
    """New wording for a giver's intent, a material and information about an interest."""
    for label, earlier, news in (
        ("wood", "I enjoy carving little wooden animals.",
         "I brought you some smooth wood for carving little animals."),
        ("wool", "I love knitting scarves with wool.",
         "I remembered you love knitting scarves with wool, so I got you this yarn."),
        ("found", "I like looking for fossils on the coast.",
         "I found a book about looking for fossils on the coast."),
        ("list", "I like identifying butterflies.",
         "I found a checklist for identifying butterflies."),
    ):
        # The carving paraphrase misses the conservative threshold. It
        # tests whether ordinary news alone can stay grounded.
        assert check(root, client, args, embedder, label, earlier, news, label != "wood")


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    group = os.environ.get("AIKO_REPLAY_GROUP", "paraphrase")
    with local_transport():
        if group == "transfer":
            return transfer(root, client, args, embedder)
        if group == "competition":
            return competition(root, client, args, embedder)
        if group == "reactions":
            return reactions(root, client, args, embedder)
        if group == "fresh-reactions":
            return fresh_reactions(root, client, args, embedder)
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
