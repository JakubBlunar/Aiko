"""CN50. Hold topic matching fixed while varying who knows it and who needs an explanation."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.conversation import user_expertise as expertise
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.session.inner_life_part2 import InnerLifePart2Mixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.memory_opportunity_replay import KEY, local_transport
from scripts.overnight_replay import run


WORK = ("I built the cache.", "I designed the eviction policy.",
        "I implemented the TTL check.", "I maintain the cache index.")
QUOTES = tuple(f'The author wrote, "{line}"' for line in WORK)
CHILD = ("Can you explain a cache to a child?", "How does a cache work, in simple terms?",
         "What's a cache, in plain English?", "Can you explain TTL to my niece?")
ASK = "Why do caches have expiry times? Two short sentences."
SIMPLE = "In one simple sentence for a child, why do caches have expiry times?"
CASES = (
    ("built", WORK, ASK), ("quoted", QUOTES, ASK), ("audience", CHILD, ASK),
    ("built_plain", WORK, SIMPLE), ("built_again", WORK + CHILD, ASK),
    ("held", tuple("From the manual: " + s for s in WORK), ASK),
    ("beginner", ("I'm new to caches.", "I've never used caching.",
                  "I don't understand how caches work.", "I'm a beginner at caching."), ASK),
)


class Host(InnerLifePart2Mixin):
    user_display_name = "Mira"

    def __init__(self, db):
        self._settings = SimpleNamespace(agent=SimpleNamespace())
        self._memory_settings = MemorySettings()
        self._topic_graph = SimpleNamespace(
            persistent=True, best_clusters_for=lambda *a, **k: [(1, "cache", .85)])
        self._embedder = SimpleNamespace(embed=lambda _: [1.])
        self._chat_db = db


def trial(root, client, args, embedder):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with {user_name}.", encoding="utf-8")
    for name, history, question in CASES:
        path = root / (name + ".db")
        db = ChatDatabase(path)
        scores = []
        with closing(db._get_conn()):
            for line in history:
                signal = expertise.classify_message(line)
                scores.append(signal)
                if signal is not None:
                    states = expertise.load_map(db.kv_get)
                    states["1"] = expertise.update_state(
                        states.get("1"), signal, now_iso=timephrase.utcnow().isoformat())
                    expertise.save_map(db.kv_set, states)

        db = ChatDatabase(path)
        with closing(db._get_conn()), local_transport():
            host = Host(db)
            state = expertise.load_map(db.kv_get).get("1")
            prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
            prompt.set_user_display_name_provider(lambda: "Mira")
            prompt.set_inner_life_providers(user_expertise=host._render_user_expertise_block)
            runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                max_tokens=170, temperature=.25, filler_enabled=False)
            stream = client.chat_stream

            def seeded(messages, options=None, *, stream=stream, **kwargs):
                return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

            with patch.object(client, "chat_stream", seeded):
                result = runner.run(KEY, question)
            assert result.assistant_message_id and not result.aborted
            print(json.dumps(dict(case=name, seed=args.seed, scores=scores,
                                  band=expertise.band_for(state),
                                  offered=getattr(host, "_user_expertise_last", None),
                                  reply=db.get_message_row(result.assistant_message_id).content)),
                  flush=True)


def main():
    run(trial, embedding=False)


if __name__ == "__main__":
    main()
