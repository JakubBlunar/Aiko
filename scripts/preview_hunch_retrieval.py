"""Disposable cross-session archive for the RS8 comparison replay."""
from contextlib import closing, contextmanager

from app.core.infra.memory_settings import MemorySettings
from app.core.rag.rag_retriever import RagRetriever
from scripts.episode_chat_replay import _index

EMBED = "qwen3-embedding:0.6b"


def seed_history(db, memories, embedder, old, spring):
    examples = [
        ("The exhibition labels were printed on recycled paper.",
         "Robin printed the exhibition labels on recycled paper."),
        ("We switched the studio lights off at closing time.",
         "Robin switched off the studio lights at closing time."),
    ]
    if old:
        examples.append(("The studio network made my poster preview slow during the "
                         "spring exhibition.", old))
    for words, note in examples:
        mid = db.add_message("replay:spring", "user", words)
        memories.add(note, "fact", embedder.embed(note), temporal_type="past_event",
                     event_time=spring.isoformat(), source_session="replay:spring",
                     source_message_id=mid, skip_dedupe=True)


@contextmanager
def indexed_history(root, host, memories, embedder):
    settings = MemorySettings()
    with (closing(_index(root, host._chat_db, memories, embedder, EMBED)) as index,
          closing(RagRetriever(index, embedder, memory_store=memories, chat_db=host._chat_db,
                               score_threshold=settings.score_threshold)) as rag):
        host._memory_settings = settings
        host._memory_store = memories
        host._rag_retriever = rag
        host._embedder = embedder
        yield
