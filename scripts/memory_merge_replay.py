"""Replay fictional near-duplicate memory writes with local embeddings and isolated stores."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import requests

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.companion_pattern_replay import BASE, LocalEmbeddings, require_local_model


# Expected number of distinct facts after both writes.
CASES = (
    ("case repair", "Robin repairs Aiko's violin case.",
     "Aiko repairs Robin's violin case.", 2),
    ("different owner in a paraphrase", "Robin mended Aiko's violin case.",
     "It was Robin's violin case that Aiko fixed.", 2),
    ("postcard count", "The blue binder holds twelve postcards.",
     "The blue binder holds thirteen postcards.", 2),
    ("second measurement", "The folder holds 20 drawings and 12 photographs.",
     "The folder holds 20 drawings and 13 photographs.", 2),
    ("same count", "The blue binder holds twelve postcards.",
     "The blue binder holds 12 postcards.", 1),
    ("same repair", "Robin repairs Aiko's violin case.",
     "Robin repairs Aiko's violin case.", 1),
    ("same habit", "Robin usually keeps the spare key in a blue tin.",
     "Robin normally keeps the spare key in a blue tin.", 1),
)


def main():
    model = "qwen3-embedding:0.6b"
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    misses = []
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as tmp:
        session.trust_env = False
        require_local_model(session, BASE, model)
        embedder = LocalEmbeddings(session, model)
        for i, (name, first, second, expected) in enumerate(CASES):
            path = Path(tmp) / f"{i}.db"
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                a, b = embedder.embed(first), embedder.embed(second)
                store.add(first, "fact", a)
                store.add(second, "fact", b)
                active = [row.content for row in store.list_recent(limit=5)
                          if row.tier != "archive"]
                count = len(active)
                print(f"{name}: cosine={np.dot(a, b):.3f} expected={expected} stored={count}")
                expected_texts = {first, second} if expected == 2 else {first}
                if count != expected or set(active) != expected_texts:
                    misses.append(name)
    if misses:
        raise SystemExit("Review: " + ", ".join(misses))


if __name__ == "__main__":
    main()
