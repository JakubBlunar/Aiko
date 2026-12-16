"""Tests for the Phase 4c CuriosityWorker."""
from __future__ import annotations

import unittest
from dataclasses import dataclass
from typing import Any

from app.core.proactive.curiosity_subject import MODE_PERSON, MODE_SUBJECT
from app.core.proactive.curiosity_worker import (
    CuriosityWorker,
    _clean_curiosity_output,
    _looks_like_question,
    _word_count,
)


@dataclass
class _FakeMemory:
    id: int
    content: str
    kind: str
    embedding: list[float]
    salience: float
    source_session: str | None = None
    source_message_id: int | None = None


class _FakeMemoryStore:
    def __init__(self) -> None:
        self.adds: list[_FakeMemory] = []
        self._next_id = 1

    def add(
        self,
        *,
        content: str,
        kind: str,
        embedding: list[float],
        salience: float,
        source_session: str | None = None,
        source_message_id: int | None = None,
        metadata: dict[str, Any] | None = None,
        **_extra,
    ) -> _FakeMemory | None:
        mem = _FakeMemory(
            id=self._next_id,
            content=content,
            kind=kind,
            embedding=list(embedding),
            salience=salience,
            source_session=source_session,
            source_message_id=source_message_id,
        )
        self._next_id += 1
        self.adds.append(mem)
        return mem


class _FakeEmbedder:
    def embed(self, text: str) -> list[float]:
        return [float(len(text))]


@dataclass
class _FakeInterest:
    """Mimics topic_graph.InterestActivity (has .label / .days_since)."""

    label: str
    days_since: float | None = None
    size: int = 5


class _FakeOllama:
    def __init__(self, output: str = "") -> None:
        self.calls = 0
        self.output = output
        self.last_messages: list[dict[str, str]] = []

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        options: dict[str, Any] | None = None,
        model: str | None = None,
        **kwargs: Any,
    ) -> str:
        self.calls += 1
        self.last_messages = messages
        return self.output


def _make(
    *,
    ollama_output: str = (
        "Maybe ask Jacob what he meant by 'weird week' — sounds layered."
    ),
    min_turns_between: int = 1,
    min_seconds_between: float = 0.0,
    max_user_word_count: int = 8,
    has_components: bool = True,
    interest_rows: list | None = None,
    cluster_anchor_enabled: bool = True,
    quiet_min_days: float = 7.0,
    # K87 off by default so the pre-existing cases stay about the
    # person path they were written for; SubjectQuotaTests turns it on.
    subject_quota: float = 0.0,
) -> tuple[CuriosityWorker, _FakeOllama, _FakeMemoryStore]:
    ollama = _FakeOllama(ollama_output)
    memory = _FakeMemoryStore()
    embedder = _FakeEmbedder()
    worker = CuriosityWorker(
        ollama=ollama if has_components else None,
        memory_store=memory if has_components else None,
        embedder=embedder if has_components else None,
        model="qwen3:4b",
        min_turns_between=min_turns_between,
        min_seconds_between=min_seconds_between,
        max_user_word_count=max_user_word_count,
        user_display_name_provider=lambda: "Jacob",
        interest_provider=(
            (lambda: interest_rows) if interest_rows is not None else None
        ),
        cluster_anchor_enabled=cluster_anchor_enabled,
        quiet_min_days=quiet_min_days,
        subject_quota=subject_quota,
    )
    return worker, ollama, memory


class WordCountTests(unittest.TestCase):
    def test_word_count_basic(self) -> None:
        self.assertEqual(_word_count(""), 0)
        self.assertEqual(_word_count("hi there"), 2)
        self.assertEqual(_word_count("don't worry, friend"), 3)


class LooksLikeQuestionTests(unittest.TestCase):
    def test_question_mark(self) -> None:
        self.assertTrue(_looks_like_question("how are you doing?"))

    def test_starts_with_what(self) -> None:
        self.assertTrue(_looks_like_question("What about that"))

    def test_plain_statement(self) -> None:
        self.assertFalse(_looks_like_question("yeah just chillin"))


class CleanCuriosityOutputTests(unittest.TestCase):
    def test_passes_through_well_formed(self) -> None:
        text = "Maybe ask Jacob what he meant by chess."
        self.assertEqual(_clean_curiosity_output(text), text)

    def test_strips_quotes(self) -> None:
        text = '"Maybe ask Jacob about today."'
        self.assertEqual(
            _clean_curiosity_output(text),
            "Maybe ask Jacob about today.",
        )

    def test_rejects_no_prefix(self) -> None:
        self.assertEqual(
            _clean_curiosity_output("Just ask him something."),
            "",
        )

    def test_salvages_almost_prefix(self) -> None:
        out = _clean_curiosity_output(
            "  ask jacob how he's holding up.",
        )
        self.assertTrue(out.lower().startswith("maybe ask jacob"))


class CuriosityWorkerTests(unittest.TestCase):
    def test_follow_up_must_not_add_a_weekday_or_number(self):
        for line, detail, saved in (
            ("Monday club met Tuesday.", "why they skipped Wednesday", False),
            ("Monday club met Tuesday.", "what changed on Tuesday", True),
            ("I finished 12 pages.", "how page 2 went", False),
            ("I finished 12 pages.", "what those 12 pages covered", True),
            ("The meeting moved.", "how 3:15 worked out", False),
        ):
            with self.subTest(detail=detail):
                worker, _, memory = _make(ollama_output=f"Maybe ask Jacob {detail}.")
                worker.maybe_run(session_key="s1", user_text=line, assistant_text="Ah, I see.",
                                 arc_label="casual_check_in")
                self.assertEqual(bool(memory.adds), saved)

    def test_writes_open_question_on_shallow_short_turn(self) -> None:
        worker, ollama, memory = _make()
        result = worker.maybe_run(
            session_key="s1",
            user_text="yeah, sounds nice",
            assistant_text="Glad you like it.",
            arc_label="casual_check_in",
        )
        self.assertIsNotNone(result)
        self.assertEqual(ollama.calls, 1)
        self.assertEqual(len(memory.adds), 1)
        self.assertEqual(memory.adds[0].kind, "open_question")
        self.assertTrue(memory.adds[0].content.startswith("Maybe ask Jacob"))

    def test_skips_when_user_already_asked(self) -> None:
        worker, ollama, memory = _make()
        result = worker.maybe_run(
            session_key="s1",
            user_text="how was your day?",
            assistant_text="Oh, fine!",
            arc_label="casual_check_in",
        )
        self.assertIsNone(result)
        self.assertEqual(ollama.calls, 0)
        self.assertEqual(memory.adds, [])

    def test_skips_when_user_too_long(self) -> None:
        worker, ollama, _memory = _make(max_user_word_count=4)
        result = worker.maybe_run(
            session_key="s1",
            user_text="yeah I think so probably maybe",
            assistant_text="Cool.",
            arc_label="casual_check_in",
        )
        self.assertIsNone(result)
        self.assertEqual(ollama.calls, 0)

    def test_skips_when_arc_not_shallow(self) -> None:
        worker, ollama, _memory = _make()
        result = worker.maybe_run(
            session_key="s1",
            user_text="yeah",
            assistant_text="...",
            arc_label="support",
        )
        self.assertIsNone(result)
        self.assertEqual(ollama.calls, 0)

    def test_throttles_by_turns(self) -> None:
        worker, ollama, _memory = _make(min_turns_between=3)
        # First fires.
        first = worker.maybe_run(
            session_key="s1",
            user_text="ok",
            assistant_text="...",
            arc_label="casual_check_in",
        )
        self.assertIsNotNone(first)
        # Next two are throttled.
        for _ in range(2):
            r = worker.maybe_run(
                session_key="s1",
                user_text="ok",
                assistant_text="...",
                arc_label="casual_check_in",
            )
            self.assertIsNone(r)
        # Fourth turn passes the gate.
        again = worker.maybe_run(
            session_key="s1",
            user_text="ok",
            assistant_text="...",
            arc_label="casual_check_in",
        )
        self.assertIsNotNone(again)

    def test_skips_when_components_disabled(self) -> None:
        worker, ollama, _memory = _make(has_components=False)
        result = worker.maybe_run(
            session_key="s1",
            user_text="yeah",
            assistant_text="...",
            arc_label="casual_check_in",
        )
        self.assertIsNone(result)

    def test_skips_when_llm_returns_garbage(self) -> None:
        worker, ollama, memory = _make(ollama_output="lol nope")
        result = worker.maybe_run(
            session_key="s1",
            user_text="yeah",
            assistant_text="...",
            arc_label="casual_check_in",
        )
        self.assertIsNone(result)
        self.assertEqual(memory.adds, [])
        # The throttle counter advances even on a refusal so a flaky
        # model can't make us spin on every turn.
        self.assertEqual(worker.stats()["scheduled"], 1)


class ClusterAnchorTests(unittest.TestCase):
    """K65c: anchor the follow-up on a known-but-quiet interest."""

    def _sys_prompt(self, ollama: _FakeOllama) -> str:
        return ollama.last_messages[0]["content"]

    def test_anchors_on_quiet_interest(self) -> None:
        worker, ollama, _ = _make(
            ollama_output="Maybe ask Jacob what he enjoys about rock climbing.",
            interest_rows=[_FakeInterest("rock climbing", days_since=30.0)],
        )
        result = worker.maybe_run(
            session_key="s1",
            user_text="yeah, sounds nice",
            assistant_text="Glad you like it.",
            arc_label="casual_check_in",
        )
        self.assertIsNotNone(result)
        self.assertIn("rock climbing", self._sys_prompt(ollama))
        self.assertEqual(worker.stats()["anchored_on_interest"], 1)

    def test_picks_quietest_interest(self) -> None:
        worker, ollama, _ = _make(
            ollama_output="Maybe ask Jacob about the old band stuff.",
            interest_rows=[
                _FakeInterest("rust", days_since=8.0),
                _FakeInterest("the band", days_since=45.0),
                _FakeInterest("cooking", days_since=12.0),
            ],
        )
        worker.maybe_run(
            session_key="s1",
            user_text="ok cool",
            assistant_text="...",
            arc_label="casual_check_in",
        )
        # Largest days_since wins.
        self.assertIn("the band", self._sys_prompt(ollama))

    def test_recent_interests_fall_back_to_legacy(self) -> None:
        worker, ollama, _ = _make(
            interest_rows=[_FakeInterest("rust", days_since=2.0)],
            quiet_min_days=7.0,
        )
        result = worker.maybe_run(
            session_key="s1",
            user_text="yeah",
            assistant_text="...",
            arc_label="casual_check_in",
        )
        self.assertIsNotNone(result)
        # No quiet interest cleared the threshold -> legacy prompt, no anchor.
        self.assertNotIn("rust", self._sys_prompt(ollama))
        self.assertEqual(worker.stats()["anchored_on_interest"], 0)

    def test_unknown_days_since_treated_as_dormant(self) -> None:
        worker, ollama, _ = _make(
            ollama_output="Maybe ask Jacob about gardening again sometime.",
            interest_rows=[_FakeInterest("gardening", days_since=None)],
        )
        worker.maybe_run(
            session_key="s1",
            user_text="ok",
            assistant_text="...",
            arc_label="casual_check_in",
        )
        self.assertIn("gardening", self._sys_prompt(ollama))

    def test_switch_off_disables_anchor(self) -> None:
        worker, ollama, _ = _make(
            interest_rows=[_FakeInterest("rock climbing", days_since=30.0)],
            cluster_anchor_enabled=False,
        )
        result = worker.maybe_run(
            session_key="s1",
            user_text="yeah",
            assistant_text="...",
            arc_label="casual_check_in",
        )
        self.assertIsNotNone(result)
        self.assertNotIn("rock climbing", self._sys_prompt(ollama))
        self.assertEqual(worker.stats()["anchored_on_interest"], 0)

    def test_no_provider_is_legacy(self) -> None:
        worker, ollama, _ = _make()  # interest_rows=None -> no provider
        result = worker.maybe_run(
            session_key="s1",
            user_text="yeah",
            assistant_text="...",
            arc_label="casual_check_in",
        )
        self.assertIsNotNone(result)
        self.assertEqual(worker.stats()["anchored_on_interest"], 0)


# ── K87: curiosity that isn't about him ─────────────────────────────

_SUBJECT_LINE = (
    "Maybe bring up that cold brew tastes better on the second day."
)


class SubjectModeOutputTests(unittest.TestCase):
    def test_only_the_catalogue_branch_can_choose_research_without_a_prefix(self):
        question = "Which language did Val Kerry write Copper Lane in?"
        self.assertEqual(_clean_curiosity_output(question, mode=MODE_SUBJECT), "")
        for text in (question, "Research: " + question):
            with self.subTest(text=text):
                self.assertEqual(_clean_curiosity_output(
                    text, mode=MODE_SUBJECT, question_only=True,
                ), "Research: " + question)
        for text in ("Does Echo Bay freeze?", "How wide is Lime River?",
                     "In which language was Copper Lane written?", "By whom was it published?",
                     "Who composed Sunward?", "When did the west pier open?"):
            self.assertEqual(_clean_curiosity_output(
                "Research: " + text, mode=MODE_SUBJECT,
            ), "Research: " + text)

    def test_no_research_from_fragments_passes_or_conflicting_drafts(self):
        for text in (
            "PASS", "PASS\nDoes Echo Bay freeze?", "Maybe bring up frost patterns.",
            "Research: Echo Bay", "Research: Echo Bay ice records?", "What about Echo Bay?",
            "Research: Does Echo Bay freeze? Why?", "Does Echo Bay freeze?\nPASS",
            "Research: When did", "Research: When?", "Research: Is " + "x " * 120 + "real?",
        ):
            with self.subTest(text=text):
                self.assertEqual(_clean_curiosity_output(
                    text, mode=MODE_SUBJECT, question_only=True,
                ), "")
                if text.startswith("Research:"):
                    self.assertEqual(_clean_curiosity_output(text, mode=MODE_SUBJECT), "")

    def test_the_subject_prefix_is_accepted(self) -> None:
        self.assertEqual(
            _clean_curiosity_output(_SUBJECT_LINE, mode=MODE_SUBJECT),
            _SUBJECT_LINE,
        )

    def test_a_bare_bring_up_is_salvaged(self) -> None:
        out = _clean_curiosity_output(
            "bring up that the garden smells different after rain.",
            mode=MODE_SUBJECT,
        )
        self.assertTrue(out.lower().startswith("maybe bring up"))

    def test_the_ask_prefix_is_rejected_in_subject_mode(self) -> None:
        self.assertEqual(
            _clean_curiosity_output(
                "Maybe ask Jacob how his week went.", mode=MODE_SUBJECT,
            ),
            "",
        )

    def test_the_bring_up_prefix_is_rejected_in_person_mode(self) -> None:
        self.assertEqual(_clean_curiosity_output(_SUBJECT_LINE), "")


class SubjectQuotaTests(unittest.TestCase):
    @staticmethod
    def _sys_prompt(ollama: _FakeOllama) -> str:
        return next(
            m["content"] for m in ollama.last_messages if m["role"] == "system"
        )

    def _run(self, worker: CuriosityWorker):
        return worker.maybe_run(
            session_key="s1",
            user_text="yeah",
            assistant_text="...",
            arc_label="casual_check_in",
        )

    def test_a_cold_start_drafts_her_own_subject_first(self) -> None:
        worker, ollama, memory = _make(
            ollama_output=_SUBJECT_LINE, subject_quota=0.4,
        )
        result = self._run(worker)
        self.assertIsNotNone(result)
        self.assertIn("Maybe bring up", self._sys_prompt(ollama))
        self.assertEqual(memory.adds[0].content, _SUBJECT_LINE)
        self.assertEqual(worker.stats()["subject_mode"], 1)

    def test_the_quota_alternates_rather_than_sticking(self) -> None:
        worker, ollama, _ = _make(subject_quota=0.4)
        modes: list[str] = []
        for _ in range(10):
            self._run(worker)
            prompt = self._sys_prompt(ollama)
            modes.append(
                MODE_SUBJECT if "Maybe bring up" in prompt else MODE_PERSON
            )
        self.assertEqual(modes.count(MODE_SUBJECT), 4)

    def test_a_zero_quota_never_leaves_the_person_path(self) -> None:
        worker, ollama, _ = _make(subject_quota=0.0)
        for _ in range(5):
            self._run(worker)
            self.assertNotIn("Maybe bring up", self._sys_prompt(ollama))
        self.assertEqual(worker.stats()["subject_mode"], 0)

    def test_a_subject_draft_that_asks_about_him_is_discarded(self) -> None:
        # The prefix is right but the content drifted back to
        # interviewing. Storing it would let the quota be satisfied by
        # wording rather than by substance.
        worker, _ollama, memory = _make(
            ollama_output="Maybe bring up how his week has been going.",
            subject_quota=1.0,
        )
        self.assertIsNone(self._run(worker))
        self.assertEqual(memory.adds, [])
        self.assertEqual(worker.stats()["subject_mode_rejected"], 1)

    def test_the_subject_prompt_forbids_asking_about_him(self) -> None:
        worker, ollama, _ = _make(
            ollama_output=_SUBJECT_LINE, subject_quota=1.0,
        )
        self._run(worker)
        prompt = self._sys_prompt(ollama)
        self.assertIn("NOT be a question about Jacob", prompt)


if __name__ == "__main__":
    unittest.main()
