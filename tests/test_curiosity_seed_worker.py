"""Tests for :mod:`app.core.proactive.curiosity_seed_worker` (K9).

Since schema v29 the worker writes into the cue pool rather than the
memories table, so these run against a real :class:`CueStore` on a
throwaway database -- the pool's state machine is the thing the worker's
pacing now depends on, and stubbing it would only test the stub.

The LLM, topic graph and embedder stay mocked: the interesting behaviour
is the filter chain between them and the write.
"""
from __future__ import annotations

import hashlib
import json
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any

import numpy as np

from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import CueStore
from app.core.proactive.curiosity_seed_worker import CuriositySeedWorker


# ── stubs ────────────────────────────────────────────────────────────


class _StubEmbedder:
    """Deterministic embedder: hash text into a 4-D unit vector.

    Uses md5 rather than ``hash()``: Python randomizes string hashing per
    process, so the previous version drew a different vector for the same
    text on every run. With only four dimensions the two seeds in
    ``_MIXED_PAYLOAD`` occasionally landed close enough for the novelty
    filter to drop one, which made ``SubjectQuotaTests`` fail on roughly
    one process in forty (``PYTHONHASHSEED=14`` is a reproducer). A stub
    that is only *usually* deterministic is worse than a random one,
    because the failure looks like a real regression.
    """

    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed(self, text: str) -> np.ndarray:
        self.calls.append(text)
        digest = hashlib.md5(text.encode("utf-8")).digest()
        seed = int.from_bytes(digest[:4], "little")
        rng = np.random.default_rng(seed)
        v = rng.standard_normal(4).astype(np.float32)
        n = float(np.linalg.norm(v))
        return v / n if n > 0 else v


class _StubTopicGraph:
    """Always returns the configured (sim, id) tuple. Tests vary it."""

    def __init__(self, *, best_sim: float = 0.0, best_id: int | None = 1) -> None:
        self.best_sim = best_sim
        self.best_id = best_id
        self.calls = 0

    def best_match(self, vec: np.ndarray) -> tuple[float, int | None]:
        self.calls += 1
        return self.best_sim, self.best_id

    def topic_clusters(self) -> list[Any]:
        return []

    def is_close_to_any_cluster(self, vec, threshold=None) -> bool:  # noqa: D401
        thr = threshold if threshold is not None else 0.65
        return self.best_sim >= thr


class _StubOllama:
    """Yields the configured chunks for ``chat_stream``."""

    def __init__(self, payload: str) -> None:
        self._payload = payload
        self.calls = 0

    def chat_stream(self, *args: Any, **kwargs: Any):
        self.calls += 1
        yield self._payload


# ── helpers ──────────────────────────────────────────────────────────


def _agent_settings(**overrides: Any) -> SimpleNamespace:
    base = dict(
        curiosity_seed_enabled=True,
        curiosity_seed_max_active=6,
        curiosity_seed_max_per_run=2,
        curiosity_seed_min_novelty=0.85,
        topic_graph_filter_threshold=0.65,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _memory_settings() -> SimpleNamespace:
    return SimpleNamespace(curiosity_seed_interval_seconds=3600)


_GOOD_PAYLOAD = (
    '{"seeds": ['
    '{"topic": "your favourite tea ritual", '
    ' "prompt_text": "I have been wondering what your perfect tea moment looks like.", '
    ' "why": "small, sensory, easy to share."}, '
    '{"topic": "morning lighting habits", '
    ' "prompt_text": "Off-topic, but do you ever notice how morning light hits the room?", '
    ' "why": "ambient curiosity"}'
    ']}'
)


def _motivated_payload(raw):
    """Supply the new contract for fixtures about novelty, pacing and quota.

    Tests of malformed/unmotivated output explicitly opt out of this adapter.
    """
    try:
        data = json.loads(raw)
    except ValueError:
        return raw
    for seed in data.get("seeds", []):
        if not isinstance(seed, dict):
            continue
        seed.setdefault("inspiration", "persona")
        seed.setdefault("useful_because", "Offer a concrete sensory detail to share and explore.")
        if isinstance(seed.get("why"), str) and len(seed["why"]) < 8:
            seed["why"] = "Persona connection: " + seed["why"]
    return json.dumps(data)


class _Fixture(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.store = CueStore(ChatDatabase(Path(tmp.name) / "chat.db"))

    def _stock(self, *args, **kwargs):
        payload = dict(kwargs.pop("payload", {}))
        payload.setdefault("quality", {"version": 1,
                           "useful_because": "Explore an existing useful curiosity."})
        return self.store.add(*args, payload=payload, **kwargs)

    def _build(
        self,
        *,
        payload: str = _GOOD_PAYLOAD,
        summary: str = "Recent chat: about coffee",
        best_sim: float = 0.0,
        motivate: bool = True,
        **overrides: Any,
    ) -> CuriositySeedWorker:
        self.graph = _StubTopicGraph(best_sim=best_sim)
        self.ollama = _StubOllama(_motivated_payload(payload) if motivate else payload)
        self.embedder = _StubEmbedder()
        return CuriositySeedWorker(
            cue_store_provider=lambda: self.store,
            topic_graph=self.graph,
            embedder=self.embedder,
            ollama=self.ollama,
            chat_model="test-model",
            cancel_event=threading.Event(),
            agent_settings=_agent_settings(**overrides),
            memory_settings=_memory_settings(),
            persona_provider=lambda: "Curiosity:\n- loves rituals",
            rolling_summary_provider=lambda: summary,
            user_display_name_provider=lambda: "Jacob",
            assistant_display_name_provider=lambda: "Aiko",
        )

    def _pending(self) -> list:
        return self.store.pending("curiosity_seed", limit=20)


# ── tests ────────────────────────────────────────────────────────────


class WriteShapeTests(_Fixture):
    def test_seeds_land_in_the_pool_as_pending_cues(self) -> None:
        worker = self._build()
        result = worker.run()
        self.assertGreaterEqual(result.get("wrote", 0), 1)
        rows = self._pending()
        self.assertEqual(len(rows), result["wrote"])
        for row in rows:
            self.assertEqual(row.cue_type, "curiosity_seed")
            self.assertTrue(row.subject)
            # Two readers, two fields: the seeds block lists the bare
            # subject, the narrative weaver speaks the prompt sentence.
            self.assertTrue(row.payload.get("prompt_text"))
            self.assertEqual(row.payload.get("source"), "llm")
            self.assertIn("candidate_score", row.payload)

    def test_the_subject_is_embedded_for_later_matching(self) -> None:
        """Consumption cosines against this vector, so it has to be stored."""
        worker = self._build()
        worker.run()
        rows = self.store.pending(
            "curiosity_seed", limit=20, with_embedding=True,
        )
        self.assertTrue(rows)
        self.assertIsNotNone(rows[0].embedding)


class GraphFilterTests(_Fixture):
    def test_high_graph_sim_rejects_all_candidates(self) -> None:
        # Every candidate's best_match returns 0.99 -> above the
        # 0.65 default filter threshold -> all rejected.
        worker = self._build(best_sim=0.99)
        result = worker.run()
        self.assertEqual(result.get("wrote", 0), 0)
        self.assertGreaterEqual(result.get("rejected_graph", 0), 1)
        self.assertEqual(self._pending(), [])


class NoveltyFilterTests(_Fixture):
    def test_an_existing_pending_seed_blocks_a_near_duplicate(self) -> None:
        worker = self._build()
        # Collapse every candidate onto one vector, then queue a seed
        # already carrying it: the novelty filter reads the pool, so a
        # duplicate of pending stock is what it must catch.
        fixed = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
        worker._embedder.embed = lambda text: fixed  # type: ignore[assignment]
        self._stock(
            "curiosity_seed", "placeholder", "placeholder", embedding=fixed,
        )

        result = worker.run()
        self.assertEqual(result.get("wrote", 0), 0)
        self.assertGreaterEqual(result.get("rejected_novelty", 0), 1)


class DemandTests(_Fixture):
    def test_disabled_is_a_hard_veto(self) -> None:
        worker = self._build(curiosity_seed_enabled=False)
        self.assertFalse(
            worker.is_ready(now=datetime.now(timezone.utc), last_run_at=None),
        )
        signal = worker.demand(
            now=datetime.now(timezone.utc), last_run_at=None,
        )
        self.assertEqual(signal.pressure, 0.0)

    def test_an_empty_shelf_is_maximum_pressure(self) -> None:
        worker = self._build()
        signal = worker.demand(
            now=datetime.now(timezone.utc), last_run_at=None,
        )
        self.assertEqual(signal.pressure, 1.0)
        self.assertTrue(signal.needs_llm)

    def test_a_full_shelf_reports_none(self) -> None:
        """max_active stopped being a cap and became the target stock."""
        worker = self._build(curiosity_seed_max_active=2)
        self._stock("curiosity_seed", "one", "one")
        self._stock("curiosity_seed", "two", "two")
        signal = worker.demand(
            now=datetime.now(timezone.utc), last_run_at=None,
        )
        self.assertEqual(signal.pressure, 0.0)

    def test_spending_a_seed_reopens_demand(self) -> None:
        worker = self._build(curiosity_seed_max_active=2)
        first = self._stock("curiosity_seed", "one", "one")
        self._stock("curiosity_seed", "two", "two")
        self.store.mark_used(first, evidence="test")
        signal = worker.demand(
            now=datetime.now(timezone.utc), last_run_at=None,
        )
        self.assertGreater(signal.pressure, 0.0)


class ParseTests(_Fixture):
    def test_returns_empty_on_invalid_json(self) -> None:
        worker = self._build(payload="not json at all")
        result = worker.run()
        self.assertEqual(result.get("wrote", 0), 0)
        self.assertEqual(result.get("checked", 0), 0)


# ── K87: seeds that aren't about him ────────────────────────────────


_MIXED_PAYLOAD = (
    '{"seeds": ['
    '{"topic": "your favourite tea ritual", '
    ' "prompt_text": "I have been wondering what your perfect tea moment '
    'looks like.", "why": "small and sensory", "about": "user"}, '
    '{"topic": "second-day cold brew", '
    ' "prompt_text": "Cold brew seems to taste rounder the next morning.", '
    ' "why": "worth testing", "about": "subject"}'
    ']}'
)


class SubjectQuotaTests(_Fixture):
    def _abouts(self) -> list[str]:
        return [r.payload.get("about") for r in self._pending()]

    def test_the_label_is_recorded_on_the_cue(self) -> None:
        worker = self._build(payload=_MIXED_PAYLOAD)
        worker.run()
        self.assertEqual(sorted(self._abouts()), ["person", "subject"])

    def test_a_starved_pool_writes_the_subject_seed_first(self) -> None:
        # One write per run, and the model listed the bond-scoped seed
        # first. Without the reorder the subject seed never lands.
        worker = self._build(
            payload=_MIXED_PAYLOAD, curiosity_seed_max_per_run=1,
        )
        result = worker.run()
        self.assertEqual(result["wrote"], 1)
        self.assertEqual(result["wrote_subject"], 1)
        self.assertEqual(self._abouts(), ["subject"])

    def test_a_pool_already_at_quota_keeps_the_model_order(self) -> None:
        for i in range(4):
            self._stock(
                "curiosity_seed", f"own {i}", f"own {i}",
                payload={"about": "subject"},
            )
        worker = self._build(
            payload=_MIXED_PAYLOAD,
            curiosity_seed_max_per_run=1,
            curiosity_seed_max_active=10,
        )
        result = worker.run()
        self.assertEqual(result["wrote_subject"], 0)

    def test_a_zero_quota_keeps_the_model_order(self) -> None:
        worker = self._build(
            payload=_MIXED_PAYLOAD,
            curiosity_seed_max_per_run=1,
            curiosity_subject_quota=0.0,
        )
        result = worker.run()
        self.assertEqual(result["wrote_subject"], 0)

    def test_a_subject_label_on_a_question_about_him_is_overruled(self) -> None:
        payload = (
            '{"seeds": [{"topic": "his commute", "prompt_text": "I wonder '
            'how his commute has been treating him.", "why": "care", '
            '"about": "subject"}]}'
        )
        worker = self._build(payload=payload)
        result = worker.run()
        self.assertEqual(result["wrote_subject"], 0)
        self.assertEqual(self._abouts(), ["person"])

    def test_an_unlabelled_seed_is_read_from_its_text(self) -> None:
        payload = (
            '{"seeds": [{"topic": "second-day cold brew", "prompt_text": '
            '"Cold brew seems rounder the next morning.", "why": "hmm"}]}'
        )
        worker = self._build(payload=payload)
        result = worker.run()
        self.assertEqual(result["wrote_subject"], 1)

    def test_the_prompt_asks_for_a_floor_of_subject_seeds(self) -> None:
        worker = self._build(payload=_MIXED_PAYLOAD)
        captured: dict[str, Any] = {}

        def _capture(messages, *args: Any, **kwargs: Any):
            captured["system"] = messages[0]["content"]
            yield _motivated_payload(_MIXED_PAYLOAD)

        worker._ollama.chat_stream = _capture  # type: ignore[assignment]
        worker.run()
        self.assertIn("never manufacture", captured["system"])


if __name__ == "__main__":
    unittest.main()


class WritingSeedTests(_Fixture):
    def test_spacing_does_not_hide_the_real_edit_or_rewrite_the_saved_quote(self):
        from app.core.world.writing_practice import recent_revision_contrast
        from scripts.writing_curiosity_replay import SOUND, station_item

        item = station_item(SOUND.replace(" ", "   "))
        self.assertIsNone(recent_revision_contrast([item]))
        passage = "A bicycle   rattled past the door."
        pair = recent_revision_contrast([station_item(passage)])
        self.assertEqual(pair["after"]["passage"], passage)

    def test_a_quote_of_the_new_detail_can_spark_a_question_on_its_own(self):
        from app.core.proactive.curiosity_seed_worker import _draft_sources
        from app.core.world.writing_practice import recent_revision_contrast
        from scripts.writing_curiosity_replay import CUP, SOUND, station_item

        drafts = recent_revision_contrast([station_item(CUP)])
        proof = _draft_sources("second cup", drafts)
        assert proof["before"]["quote"] == SOUND
        assert proof["after"]["quote"] == "second cup"
        assert _draft_sources("Empty Station | second cup", drafts) == proof
        assert _draft_sources('"second cup"', drafts) == proof
        assert _draft_sources("“second cup”", drafts) == proof
        assert _draft_sources(CUP[:-1].lower(), drafts)["after"]["quote"] == CUP[:-1]
        assert not _draft_sources(CUP.replace("cup", "Cup"), drafts)
        assert not _draft_sources('"second spoon"', drafts)
        assert not _draft_sources('"second cup', drafts)
        assert not _draft_sources("Some Other Station | second cup", drafts)
        assert not _draft_sources("Empty Station | footsteps echoed", drafts)
        assert not _draft_sources("Empty Station | abandoned umbrella", drafts)
        assert not _draft_sources("footsteps echoed", drafts)
        assert not _draft_sources("fictional dog | second cup", drafts)
        assert not _draft_sources("the two cups suggest someone is missing", drafts)
        contrast = "How does the shift from 'footsteps echoed' to 'second cup' feel?"
        quoted = _draft_sources(contrast, drafts)
        assert quoted["before"] == {**proof["before"], "quote": "footsteps echoed"}
        assert quoted["after"] == proof["after"]
        assert not _draft_sources("from 'second cup' to 'footsteps echoed'", drafts)
        assert not _draft_sources(contrast.replace("cup", "spoon"), drafts)
        assert not _draft_sources(contrast.replace("footsteps echoed", "rain fell"), drafts)

    def test_only_a_changed_pair_in_two_verified_saved_drafts_can_source_a_seed(self):
        from scripts.writing_curiosity_replay import CUP, LOUD, station_item

        seed = dict(topic="Company in an empty station", prompt_text="Can an object imply company?",
                    inspiration="writing", about="subject", why="footsteps echoed | second cup",
                    useful_because="A detail to bring to a conversation about empty spaces.")
        worker = self._build(payload=json.dumps({"seeds": [seed]}), motivate=False)
        item = station_item(CUP)
        worker._writing_items_provider = lambda: [item]
        for replacement in (None, LOUD):
            item = station_item(replacement)
            assert worker.run()["wrote"] == 0
        item = station_item(CUP)
        item.state["revisions"][1]["author"] = "user"
        assert worker.run()["wrote"] == 0
        item = station_item(CUP)
        item.state["revisions"][1]["text_sha256"] = "wrong"
        assert worker.run()["wrote"] == 0
        item = station_item(CUP)
        assert worker.run()["wrote"] == 1
        drafts = self._pending()[0].payload["quality"]["drafts"]
        assert drafts["before"]["quote"] == "footsteps echoed"
        assert drafts["after"]["quote"] == "second cup"
        assert drafts["after"]["ref"].startswith("17/2/")


class MotivationTests(_Fixture):
    def test_missing_motivation_is_not_filled_in_by_production(self):
        result = self._build(motivate=False).run()
        self.assertEqual(result["wrote"], 0)
        self.assertEqual(self.store.count_pending("curiosity_seed"), 0)

    def test_a_new_angle_on_a_familiar_topic_is_allowed(self):
        data = json.loads(_motivated_payload(_GOOD_PAYLOAD))
        data["seeds"] = data["seeds"][:1]
        data["seeds"][0]["new_angle"] = (
            "Explore how water temperature changes a familiar tea ritual."
        )
        result = self._build(payload=json.dumps(data), best_sim=0.95).run()
        self.assertEqual(result["wrote"], 1)
        row = self.store.pending("curiosity_seed")[0]
        self.assertIn("water temperature", row.payload["quality"]["new_angle"])

    def test_conversation_seed_keeps_only_grounded_connections(self):
        data = json.loads(_motivated_payload(_GOOD_PAYLOAD))
        supported, unsupported = data["seeds"]
        supported.update(inspiration="conversation", why="about coffee")
        unsupported.update(inspiration="conversation", why="the user roasted coffee")
        result = self._build(payload=json.dumps(data)).run()
        self.assertEqual(result["wrote"], 1)
        row, = self._pending()
        self.assertEqual(row.payload["why"], "about coffee")

    def test_a_weekday_cannot_be_anchored_to_the_seed_workers_calendar(self):
        data = json.loads(_motivated_payload(_GOOD_PAYLOAD))
        seed, _ = data["seeds"]
        data["seeds"] = [seed]
        summary = "Jacob mentioned that Tess's exhibition opens on Wednesday."
        seed.update(inspiration="conversation", why=summary,
                    prompt_text="Where will the exhibition be held?")
        for key in ("topic", "prompt_text", "useful_because", "new_angle"):
            bad = {**seed, key: "Tess's exhibition on April 10"}
            result = self._build(payload=json.dumps({"seeds": [bad]}),
                                 summary=summary, motivate=False).run()
            self.assertEqual(result["wrote"], 0)
        seed["topic"] = "Moved from Tuesday"
        result = self._build(payload=json.dumps(data), motivate=False, summary=summary).run()
        self.assertEqual(result["wrote"], 0)
        seed["topic"] = "April 10 exhibition"
        result = self._build(payload=json.dumps(data), motivate=False,
                             summary=summary + " The date is April 10.").run()
        self.assertEqual(result["wrote"], 1)

    def test_reporter_can_be_interested_without_being_involved(self):
        from app.core.proactive.curiosity_seed_worker import _assumes_participation as assumes

        report = "Jacob mentioned that Tess's exhibition opens on Friday. It's her first."
        question = "Does the date change how you prepare for it?"
        self.assertTrue(assumes(report, question, "Jacob"))
        self.assertTrue(assumes(report, "Is the exhibition you're hosting far away?", "Jacob"))
        for ask in ("Are you helping?", "How do you feel about it?", "When will she arrive?"):
            self.assertFalse(assumes(report, ask, "Jacob"))
        self.assertFalse(assumes(report + " Jacob is helping.", question, "Jacob"))
        self.assertFalse(assumes(report + " We are preparing together.", question, "Jacob"))

    def test_old_generated_seeds_are_retained_but_no_longer_fill_the_shelf(self):
        old = self.store.add("curiosity_seed", "An unrelated old invented topic", "Old topic",
                             payload={"source": "llm"})
        result = self._build().run()
        self.assertGreater(result["wrote"], 0)
        previous = next(r for r in self.store.list_for_user() if r.id == old)
        self.assertEqual(previous.state, "expired")
        self.assertEqual(previous.used_evidence, "unreviewed_seed_motivation")

    def test_nontext_fields_and_floating_dates_are_refused(self):
        for change in ({"why": []}, {"inspiration": {}}, {"useful_because": "Explore it tonight"}):
            with self.subTest(change=change):
                data = json.loads(_motivated_payload(_GOOD_PAYLOAD))
                data["seeds"] = data["seeds"][:1]
                data["seeds"][0].update(change)
                result = self._build(payload=json.dumps(data), motivate=False).run()
                self.assertEqual(result["wrote"], 0)


def test_own_plans_do_not_turn_into_questions_about_the_other_person():
    from app.core.proactive.curiosity_seed_worker import _redirects_own_plan

    quote = "trying a slower ending"
    question = "Did you try a slower ending?"
    summary = f"Robin described the tune. Ada considered {quote}."
    assert _redirects_own_plan(summary, quote, question, "Ada")
    assert not _redirects_own_plan(summary, quote, "Would slower feel sadder?", "Ada")
    for ask in ("What's your take?", "Did you think a slower ending would fit?"):
        assert not _redirects_own_plan(summary, quote, ask, "Ada")
    assert _redirects_own_plan(summary, quote, "Did you ever get to try it?", "Ada")
    assert _redirects_own_plan(summary, quote, "That ending you considered using?", "Ada")
    both = summary + f" Robin also considered {quote}."
    assert not _redirects_own_plan(both, quote, question, "Ada")
    assert not _redirects_own_plan(summary, quote, question, "Robin")
    assert not _redirects_own_plan(summary, "described the tune", question, "Ada")


def test_an_observer_can_have_an_opinion_without_being_the_creator():
    from app.core.proactive.curiosity_seed_worker import _assumes_creator

    account = "Mira described three programs. The cover names an orchestra."
    for ask in ("When you designed the cover, why blue?", "Which of your programs had a date?",
                "You named the orchestra. Did it play?"):
        assert _assumes_creator(account, ask, "Mira")
        assert not _assumes_creator("Mira designed three programs.", ask, "Mira")
        assert not _assumes_creator(account + " Mira designed them.", ask, "Mira")
        assert not _assumes_creator(account, ask, "Sam")
    assert not _assumes_creator(account, "What's your view of the cover?", "Mira")
    assert not _assumes_creator(account, "Did you design it?", "Mira")


def test_sentence_start_quote_is_restored_from_source_only():
    from app.core.proactive.curiosity_seed_worker import _source_phrase

    summary = "Two have numbers. The last uses a drawing by May."
    assert _source_phrase(summary, "the last uses a drawing") == "The last uses a drawing"
    assert _source_phrase(summary, "Two have numbers") == "Two have numbers"
    assert not _source_phrase(summary, "the last uses a photo")
    assert not _source_phrase(summary, "by may")
    assert not _source_phrase("A letter. US postage.", "us postage")


def test_a_comparison_alone_supplies_no_experience_or_ownership():
    from app.core.proactive.curiosity_seed_worker import _assumes_participation as assumes

    account = "Mira compared the travel journals."
    assert assumes(account, "How did you feel on the trip?", "Mira")
    assert assumes("The journals contain maps.", "Why are your maps so small?", "Mira")
    assert not assumes(account, "What do you think of the journals?", "Mira")
    assert not assumes(account, "Would you try a journal?", "Mira")
    assert not assumes("Mira went on the trip.", "How did you feel on the trip?", "Mira")


def test_a_report_is_not_firsthand_access_to_what_it_describes():
    from app.core.proactive.curiosity_seed_worker import _adds_experience as unsupported

    report = "Nia watched the parade."
    for claim in ("I've been listening to the parade.", "I watched the parade.",
                  "When we visited the parade, what time did it start?"):
        assert unsupported(report, claim, "Aiko")
    assert not unsupported(report, "I wonder how the parade sounded.", "Aiko")
    assert not unsupported(report, "What if I watched the parade?", "Aiko")
    assert not unsupported("Aiko watched the parade.", "I watched the parade.", "Aiko")
