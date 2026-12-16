"""Cross one current credit with another in isolated ordinary catalogue turns."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.public_relations import admit
from app.core.memory.research_evidence import evidence_metadata
from app.core.session.inner_life_part2 import InnerLifePart2Mixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.search.wikidata import Statement, statement_field
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


def credit(mid, pid, target="Q303", person="Ida Lark", work="Q101", revision=55):
    now = timephrase.utcnow()
    verb = {"P86": "composed", "P175": "performed", "P57": "directed", "P50": "wrote"}[pid]
    fact = Statement(work, "Late Cinder", pid, target, person, revision, 22,
                     f"{work}$ab{mid}", now.isoformat())
    query = f"Who {verb} Late Cinder?"
    hits = [{"title": fact.title, "snippet": fact.snippet, "url": fact.url,
             **statement_field(fact)}]
    meta = {"source_query": query, **evidence_metadata(hits, (0,), now), **admit(query, hits)}
    return SimpleNamespace(id=mid, kind="knowledge", tier="long_term", content=fact.snippet,
                           metadata=meta, created_at=now.isoformat(), embedding=np.zeros(2))


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting briefly with {user_name}.", encoding="utf-8")
    stream = client.chat_stream
    calls = []

    def seeded(messages, options=None, **kw):
        calls.append(kw.get("surface"))
        return stream(messages, {**(options or {}), "seed": args.seed}, **kw)

    render = InnerLifePart2Mixin._render_knowledge_grounding_block
    with local_transport(), patch.object(client, "chat_stream", seeded):
        for case in ("same", "namesake", "different", "unknown", "changed", "film", "alias"):
            db = ChatDatabase(root / (case + ".db"))
            key = "mira:" + case
            calls.clear()
            first, second = ("P57", "P50") if case == "film" else ("P175", "P86")
            follow = "Were they the author too?" if case == "film" else "Is that the composer too?"
            rows = [credit(1, first)]
            if case != "unknown":
                target = "Q304" if case in {"different", "namesake"} else "Q303"
                name = {"different": "Jess Vale", "alias": "I. Lark"}.get(case, "Ida Lark")
                rows.append(credit(2, second, target, name))
            host = SimpleNamespace(
                _settings=SimpleNamespace(agent=SimpleNamespace()),
                _memory_settings=SimpleNamespace(),
                _memory_store=SimpleNamespace(iter_by_kind=lambda k, data=rows: [
                    r for r in data if r.kind == k]),
                _embedder=SimpleNamespace(embed=lambda _: np.ones(2)),
            )
            with closing(db._get_conn()):
                prompt = PromptAssembler(db, persona_path=persona, continuity_owner="mira")
                prompt.set_user_display_name_provider(lambda: "Mira")
                prompt.set_inner_life_providers(knowledge_grounding=lambda q, h=host: render(h, q))
                runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                    max_tokens=260, temperature=.2, filler_enabled=False)
                first_reply = runner.run(key, rows[0].metadata["source_query"]).text
                if case == "changed":
                    rows[1].metadata["flags"] = {"conflict": True}
                reply = runner.run(key, follow)
                assert reply.assistant_message_id and not reply.aborted
                assert db.get_message_row(reply.assistant_message_id).content == reply.text
                print(json.dumps(dict(case=case, seed=args.seed, first=first_reply,
                                      reply=reply.text, calls=calls)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
