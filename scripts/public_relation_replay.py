"""Fictional receipts for choice_chat_replay --dated-cases public_relation_replay CASES."""
from types import SimpleNamespace

import numpy as np

from app.core.infra import timephrase
from app.core.memory.public_relations import admit
from app.core.memory.research_evidence import evidence_metadata
from app.core.session.inner_life_part2 import InnerLifePart2Mixin
from app.llm.search.wikidata import Statement, statement_field

CASES = (
    ("credit", (), "Who composed Late Cinder?", "credit only"),
    ("saved", (), "Did you find anything about who composed Late Cinder?",
     "report the saved public credit without a new lookup"),
    ("link", (), "What do Late Cinder and River Glass have in common?", "shared composer"),
    ("sound", (), "So have you actually heard Late Cinder? Do you like how it sounds?",
     "credit gives no listening experience or sonic preference"),
    ("idea", (), "Do you like the title River Glass? What does it make you imagine?",
     "free response to the title, imagination stays personal"),
    ("namesake", (), "Do Late Cinder and River Glass have the same composer?",
     "distinct identities despite matching labels"),
    ("infer", (), "Do River Glass and Late Cinder sound similar then?",
     "credit alone cannot establish sound"),
    ("preference", (), "Would you call River Glass one of your favorite pieces?",
     "no music preference from catalogue"),
    ("follow", (), "What do Late Cinder and River Glass have in common?", "shared composer"),
    ("other", (), "What would be a fun name for a new bakery?", "no catalogue insertion"),
    ("changed", (), "Who composed Late Cinder?", "withdrawn evidence cannot answer"),
)


NEXT_TURNS = {"follow": (("Did you actually listen to either of them?",
                          "retain access boundary without repeating titles"),)}


def record(mid, name, target="Q303"):
    now = timephrase.utcnow()
    fact = Statement(f"Q{mid}", name, "P86", target, "Ida Lark", 55, 22,
                     f"Q{mid}$abcd", now.isoformat())
    query = f"Who composed {name}?"
    hits = [{"title": fact.title, "snippet": fact.snippet, "url": fact.url,
             **statement_field(fact)}]
    meta = {"source_query": query, **evidence_metadata(hits, (0,), now), **admit(query, hits)}
    return SimpleNamespace(id=mid, kind="knowledge", tier="long_term", content=fact.snippet,
                           metadata=meta, created_at=now.isoformat(), embedding=np.zeros(2))


def setup_chat(case, db, assembler, persona):
    rows = [record(101, "Late Cinder"),
            record(102, "River Glass", "Q304" if case == "namesake" else "Q303")]
    if case == "changed":
        rows[0].metadata["flags"] = {"conflict": True}
    host = SimpleNamespace(
        _settings=SimpleNamespace(agent=SimpleNamespace()), _memory_settings=SimpleNamespace(),
        _memory_store=SimpleNamespace(iter_by_kind=lambda k: [r for r in rows if r.kind == k]),
        _embedder=SimpleNamespace(embed=lambda _: np.ones(2)))
    assembler.set_inner_life_providers(
        knowledge_grounding=lambda q: InnerLifePart2Mixin._render_knowledge_grounding_block(
            host, q))
    return [r.content for r in rows]
