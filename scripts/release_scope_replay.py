"""CN25. Change only a release qualifier, keeping semantic similarity at one."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session.inner_life_providers_mixin import InnerLifeProvidersMixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


CASES = (
    ("ordinal", "second edition", "edition 2", True),
    ("numeric", "edition 2", "second edition", True),
    ("wrong", "second edition", "edition 1", False),
    ("year", "2024 edition", "edition 2024", True),
    ("published", "2024 edition", "published in 2024", False),
    ("absent", "edition 2", "", False),
    ("stable", "stable version 2.1", "version 2.1 stable", True),
    ("beta", "version 2.1 beta", "version 2.1 beta", True),
    ("cross", "stable version 2.1", "version 2.1 beta", False),
    ("unspecified", "version 2.1 beta", "2.1", False),
    ("different", "version 2.1", "2.10", False),
)


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting briefly with {user_name}.", encoding="utf-8")
    vector = np.array([1., 0.], dtype=np.float32)
    stream = client.chat_stream
    render = InnerLifeProvidersMixin._render_knowledge_grounding_block
    calls = []

    def seeded(messages, options=None, **kw):
        calls.append(kw.get("surface"))
        return stream(messages, {**(options or {}), "seed": args.seed}, **kw)

    with local_transport(), patch.object(client, "chat_stream", seeded):
        held_out = (
            ("other", "3rd edition", "third edition", True),
            ("prior", "third edition", "second edition", False),
            ("alpha", "version 3.2 alpha", "version 3.2 beta", False),
            ("release", "version 3.2 stable", "3.2 stable", True),
        )
        for case, requested, qualifier, expected in (*CASES, *held_out):
            if (case, requested, qualifier, expected) in held_out:
                name, detail, value = "Pine Lane manual", "closing signal", "three whistles"
            else:
                name, detail, value = "Larchfield guide", "marker colour", "amber"
            path = root / (case + ".db")
            db = ChatDatabase(path)
            calls.clear()
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                store.add(
                    f"The {name} lists {value} as the {detail}.",
                    "knowledge", vector, metadata={"version": qualifier,
                                                   "source_url": "https://example.org/guide"},
                )
                question = f"What {detail} does the {name} list in {requested}?"
                host = SimpleNamespace(
                    _settings=SimpleNamespace(agent=SimpleNamespace()),
                    _memory_settings=SimpleNamespace(),
                    _memory_store=store,
                    _embedder=SimpleNamespace(embed=lambda _: vector),
                )
                prompt = PromptAssembler(db, persona_path=persona)
                prompt.set_user_display_name_provider(lambda: "Mira")
                prompt.set_inner_life_providers(knowledge_grounding=lambda q, h=host: render(h, q))
                runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                    max_tokens=260, temperature=.2, filler_enabled=False)
                result = runner.run("fiction:guide", question)
                assert result.assistant_message_id and not result.aborted
                assert db.get_message_row(result.assistant_message_id).content == result.text
                print(json.dumps(dict(case=case, seed=args.seed, expected=expected,
                                      offered=bool(render(host, question)),
                                      reply=result.text, calls=calls)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
