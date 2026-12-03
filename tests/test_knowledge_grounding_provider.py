"""Controller-level tests for the K61 knowledge-grounding provider.

Exercises ``InnerLifeProvidersMixin._render_knowledge_grounding_block``
via a minimal stub host that simulates the controller surface the
provider reads (settings + memory store + embedder). The block fires
only on informational ("question") turns when Aiko has learned facts
(``knowledge`` / ``curiosity_finding`` rows) topically close to the
question, and nudges her to commit to specifics instead of hedging.
"""
from __future__ import annotations

import unittest
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import numpy as np

from app.core.session.inner_life_providers_mixin import (
    InnerLifeProvidersMixin,
)


# ── fixtures ────────────────────────────────────────────────────────


@dataclass
class _FakeMemory:
    content: str
    kind: str
    embedding: np.ndarray


class _FakeMemoryStore:
    def __init__(self, rows: dict[str, list[_FakeMemory]] | None = None) -> None:
        self._rows = rows or {}
        self.raise_on_iter = False

    def iter_by_kind(self, kind: str) -> list[_FakeMemory]:
        if self.raise_on_iter:
            raise RuntimeError("boom")
        return list(self._rows.get(kind, []))


class _DictEmbedder:
    """Maps known text to explicit vectors; unknown text → zero vector."""

    def __init__(self, vecs: dict[str, np.ndarray]) -> None:
        self._vecs = vecs
        self.raise_on_embed = False

    def embed(self, text: str) -> np.ndarray:
        if self.raise_on_embed:
            raise RuntimeError("embed failed")
        return self._vecs.get(text, np.zeros(3, dtype=np.float32))


def _agent(**overrides: Any) -> SimpleNamespace:
    base: dict[str, Any] = dict(knowledge_grounding_enabled=True)
    base.update(overrides)
    return SimpleNamespace(**base)


def _memory_settings(**overrides: Any) -> SimpleNamespace:
    base: dict[str, Any] = dict(
        knowledge_grounding_min_similarity=0.45,
        knowledge_grounding_max_items=2,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


@dataclass
class _FakeSettings:
    agent: SimpleNamespace


class _Host(InnerLifeProvidersMixin):
    def __init__(
        self,
        *,
        memory_store: _FakeMemoryStore | None,
        embedder: _DictEmbedder | None,
        agent_settings: SimpleNamespace | None = None,
        mem_settings: SimpleNamespace | None = None,
    ) -> None:
        self._memory_store = memory_store
        self._embedder = embedder
        self._settings = _FakeSettings(agent=agent_settings or _agent())
        self._memory_settings = mem_settings or _memory_settings()


# A unit vector and an orthogonal one so cosine is exactly controllable.
_NEAR = np.array([1.0, 0.0, 0.0], dtype=np.float32)
_FAR = np.array([0.0, 1.0, 0.0], dtype=np.float32)

_QUESTION = "what is a good dark roast coffee?"
_STATEMENT = "I had a great coffee today."


def _store_with_near_knowledge() -> _FakeMemoryStore:
    return _FakeMemoryStore(
        {
            "knowledge": [
                _FakeMemory(
                    "Italian roast is one of the darkest roast levels.",
                    "knowledge",
                    _NEAR,
                ),
            ],
            "curiosity_finding": [],
        }
    )


def _embedder() -> _DictEmbedder:
    return _DictEmbedder({_QUESTION: _NEAR, _STATEMENT: _NEAR})


# ── tests ───────────────────────────────────────────────────────────


class KnowledgeGroundingProviderTests(unittest.TestCase):
    def test_legacy_prompt_with_only_recall_text_keeps_qualified_grounding(self) -> None:
        from app.core.memory.public_knowledge import without_rendered_claims

        bullet = "- The gallery opens at nine except on Sundays. [URL only, gallery.example]"
        block = "Public knowledge:\n" + bullet
        # A running two-argument assembler can first import the helper after an update.
        self.assertEqual(without_rendered_claims(block, bullet), block)

    def test_recalled_quotes_do_not_displace_public_grounding(self) -> None:
        from contextlib import closing
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app.core.infra.chat_database import ChatDatabase
        from app.core.session.context_budget_selector import RelevantContext
        from app.core.session.prompt_assembler import PromptAssembler

        row = _FakeMemory("The gallery opens at nine except on Sundays.", "knowledge", _NEAR)
        row.id = 7
        row.metadata = {"source_url": "https://gallery.example/hours"}
        question = "When does the gallery open?"
        host = _Host(memory_store=_FakeMemoryStore({"knowledge": [row]}),
                     embedder=_DictEmbedder({question: _NEAR}))
        grounding = host._render_knowledge_grounding_block(question)
        bullet = grounding.splitlines()[-1]
        with TemporaryDirectory() as tmp:
            persona = Path(tmp) / "persona.txt"
            persona.write_text(grounding, encoding="utf-8")
            db = ChatDatabase(Path(tmp) / "test.db")
            with closing(db._get_conn()):
                assembler = PromptAssembler(db, persona_path=persona)
                assembler.set_inner_life_providers(
                    knowledge_grounding=host._render_knowledge_grounding_block,
                )
                for recalled, should_keep in (
                    ({}, True), ({"8": bullet}, True),
                    ({"7": bullet.replace("URL only", "untraced")}, True), ({"7": bullet}, False),
                ):
                    context = (next(iter(recalled.values())) if recalled
                               else f'Mira doubted the claim: "{row.content}"')
                    region = RelevantContext(text=context,
                                             recalled_public_bullets=recalled)
                    assembler.set_relevant_context_provider(lambda region=region, **kw: region)
                    _, tel = assembler.assemble_with_budget(
                        "gallery", question, context_window=8192, response_budget=256,
                    )
                    self.assertTrue(tel.system_prompt.startswith(grounding))
                    self.assertEqual(tel.system_prompt.count(grounding), 1 + int(should_keep))
                    self.assertEqual(bool(tel.block_chars["knowledge_grounding_block"]),
                                     should_keep)

    def test_shortlist_keeps_strongest_duplicate_and_stable_ties(self) -> None:
        from app.core.memory.knowledge_grounding import rank_knowledge

        query = np.asarray([2.0, 0.0], dtype=np.float32)
        rows = [
            _FakeMemory(text, "knowledge", np.asarray(vec, dtype=np.float32))
            for text, vec in (
                ("Earlier weak fact", [1.0, 1.0]),
                ("Same fact", [0.6, 0.8]),
                ("Independent fact", [3.0, 0.0]),
                (" SAME FACT ", [1.0, 0.0]),
                ("Later equal fact", [2.0, 0.0]),
                ("Invalid fact", [float("nan"), 0.0]),
            )
        ]
        ranked, considered = rank_knowledge(iter(rows), query, threshold=0.5, limit=2)
        self.assertEqual(ranked, [(1.0, "Independent fact"), (1.0, "SAME FACT")])
        self.assertEqual(considered, 5)

    def test_fires_on_question_with_close_knowledge(self) -> None:
        host = _Host(
            memory_store=_store_with_near_knowledge(),
            embedder=_embedder(),
        )
        block = host._render_knowledge_grounding_block(_QUESTION)
        self.assertNotEqual(block, "")
        self.assertIn("Italian roast", block)
        self.assertIn("untraced", block.lower())

    def test_master_switch_off(self) -> None:
        host = _Host(
            memory_store=_store_with_near_knowledge(),
            embedder=_embedder(),
            agent_settings=_agent(knowledge_grounding_enabled=False),
        )
        self.assertEqual(host._render_knowledge_grounding_block(_QUESTION), "")

    def test_silent_on_non_question(self) -> None:
        host = _Host(
            memory_store=_store_with_near_knowledge(),
            embedder=_embedder(),
        )
        self.assertEqual(
            host._render_knowledge_grounding_block(_STATEMENT), ""
        )

    def test_silent_when_no_learned_rows(self) -> None:
        host = _Host(
            memory_store=_FakeMemoryStore({}),
            embedder=_embedder(),
        )
        self.assertEqual(
            host._render_knowledge_grounding_block(_QUESTION), ""
        )

    def test_silent_when_below_threshold(self) -> None:
        store = _FakeMemoryStore(
            {
                "knowledge": [
                    _FakeMemory("Unrelated fact.", "knowledge", _FAR),
                ],
            }
        )
        host = _Host(memory_store=store, embedder=_embedder())
        self.assertEqual(
            host._render_knowledge_grounding_block(_QUESTION), ""
        )

    def test_respects_max_items(self) -> None:
        store = _FakeMemoryStore(
            {
                "knowledge": [
                    _FakeMemory("Fact one about roast.", "knowledge", _NEAR),
                    _FakeMemory("Fact two about roast.", "knowledge", _NEAR),
                    _FakeMemory("Fact three about roast.", "knowledge", _NEAR),
                ],
            }
        )
        host = _Host(
            memory_store=store,
            embedder=_embedder(),
            mem_settings=_memory_settings(knowledge_grounding_max_items=2),
        )
        block = host._render_knowledge_grounding_block(_QUESTION)
        self.assertEqual(block.count("\n- "), 2)

    def test_dedupes_identical_content(self) -> None:
        store = _FakeMemoryStore(
            {
                "knowledge": [
                    _FakeMemory("Same fact.", "knowledge", _NEAR),
                ],
                "curiosity_finding": [
                    _FakeMemory("Same fact.", "curiosity_finding", _NEAR),
                ],
            }
        )
        host = _Host(memory_store=store, embedder=_embedder())
        block = host._render_knowledge_grounding_block(_QUESTION)
        self.assertEqual(block.count("- Same fact."), 1)

    def test_includes_curiosity_findings(self) -> None:
        store = _FakeMemoryStore(
            {
                "curiosity_finding": [
                    _FakeMemory(
                        "The violin originated in northern Italy.",
                        "curiosity_finding",
                        _NEAR,
                    ),
                ],
            }
        )
        host = _Host(memory_store=store, embedder=_embedder())
        block = host._render_knowledge_grounding_block(_QUESTION)
        self.assertIn("violin", block)

    def test_embed_failure_swallowed(self) -> None:
        embedder = _embedder()
        embedder.raise_on_embed = True
        host = _Host(
            memory_store=_store_with_near_knowledge(), embedder=embedder,
        )
        self.assertEqual(
            host._render_knowledge_grounding_block(_QUESTION), ""
        )

    def test_missing_store_or_embedder(self) -> None:
        self.assertEqual(
            _Host(
                memory_store=None, embedder=_embedder(),
            )._render_knowledge_grounding_block(_QUESTION),
            "",
        )
        self.assertEqual(
            _Host(
                memory_store=_store_with_near_knowledge(), embedder=None,
            )._render_knowledge_grounding_block(_QUESTION),
            "",
        )

    def test_iter_failure_swallowed(self) -> None:
        store = _store_with_near_knowledge()
        store.raise_on_iter = True
        host = _Host(memory_store=store, embedder=_embedder())
        self.assertEqual(
            host._render_knowledge_grounding_block(_QUESTION), ""
        )

    def test_short_text_ignored(self) -> None:
        host = _Host(
            memory_store=_store_with_near_knowledge(),
            embedder=_embedder(),
        )
        self.assertEqual(host._render_knowledge_grounding_block("hi?"), "")


if __name__ == "__main__":
    unittest.main()
