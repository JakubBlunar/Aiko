"""H31: the extractor mines each turn once, not once per window it lingers in.

``SummaryWorker`` advances a watermark and fires the extractor every
``summary_min_unsummarized_messages`` new messages; the extractor used to
read the trailing ``max_window_messages`` regardless of what it had already
mined, so with the shipped defaults (30 and 6) every turn was offered for
extraction about five times. These cover the watermark that stops that, and
the two cases where getting the advance rule wrong loses turns instead of
duplicating them: a failed call must not advance, and a backlog must drain
from its front rather than its back.
"""
from __future__ import annotations

import ast
import inspect
import json
import re
import textwrap
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase, MessageRow
from app.core.memory.memory_extractor import (
    MemoryExtractor,
    _fallback_kind,
    _opens_about_user,
    _opens_first_person,
)


class _Usage:
    prompt_tokens = 10
    completion_tokens = 20
    done_reason = "stop"


class _FakeOllama:
    """Records each prompt and replays a scripted list of responses."""

    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = list(responses)
        self.prompts: list[str] = []

    def chat_json(self, messages, **_kwargs):
        self.prompts.append(messages[-1]["content"])
        nxt = self._responses.pop(0) if self._responses else '{"memories": []}'
        if isinstance(nxt, Exception):
            raise nxt
        return nxt, _Usage()


class _FakeDb:
    """Just the four readers plus the kv pair the watermark uses."""

    def __init__(self, count: int = 0) -> None:
        self.rows: list[MessageRow] = []
        self.kv: dict[str, str] = {}
        for _ in range(count):
            self.append()

    def append(self, role: str | None = None, content: str | None = None) -> MessageRow:
        next_id = len(self.rows) + 1
        row = MessageRow(
            id=next_id,
            session_id="s",
            role=role or ("user" if next_id % 2 else "assistant"),
            content=content or f"line {next_id}",
            token_count=3,
            created_at="2026-08-13T10:00:00+00:00",
        )
        self.rows.append(row)
        return row

    def get_messages(self, session_id, *, limit=None, offset=None):
        rows = list(self.rows)
        return rows[-limit:] if limit else rows

    def get_messages_after(self, session_id, *, after_id, limit):
        return [r for r in self.rows if r.id > after_id][:limit]

    def get_messages_before(self, session_id, *, before_id, limit):
        return [r for r in self.rows if r.id < before_id][-limit:]

    def kv_get(self, key):
        return self.kv.get(key)

    def kv_set(self, key, value):
        self.kv[key] = str(value)


class _FakeStore:
    def __init__(self) -> None:
        self.added: list[dict] = []

    def list_recent(self, limit=50, **_kw):
        return []

    def list_top(self, limit=50, **_kw):
        return []

    def add(self, **kwargs):
        self.added.append(kwargs)
        return object()

    def _get_conn(self):
        # Evidence-backed batches recheck their message receipts before writing.
        # The real SQLite/edit path is covered in test_observation_receipts.
        def execute(_sql, params):
            row = next((r for r in self.source_db.rows if r.id == params[0]), None)
            value = (row.role, row.content, row.session_id, row.created_at) if row else None
            return SimpleNamespace(fetchone=lambda: value)

        return SimpleNamespace(execute=execute)


class _FakeEmbedder:
    def embed(self, _text):
        return [0.0, 1.0]


def _memories(*contents: str) -> str:
    return json.dumps({
        "memories": [
            {"content": c, "kind": "fact", "salience": 0.5,
             "temporal_type": "durable", "provenance": "stated",
             "basis": "reported",
             "evidence": [{"message_id": 1 + 2 * i, "quote": c}]}
            for i, c in enumerate(contents)
        ]
    })


def _build(db, ollama, store=None, **kwargs) -> MemoryExtractor:
    store = store or _FakeStore()
    store.source_db = db
    return MemoryExtractor(
        db, store, _FakeEmbedder(), ollama,
        model="m",
        **kwargs,
    )


_KEY = "memory.extractor.watermark:s"


class FirstRunTests(unittest.TestCase):
    def test_long_window_selection_guide_is_in_budget_without_a_second_call(self):
        for size in (6, 8, 30):
            db = _FakeDb(count=size)
            model = _FakeOllama([])
            self.assertEqual(_build(db, model, context_window=lambda: 8192)
                             .extract_for_session("s"), 0)
            self.assertEqual(len(model.prompts), 1)
            self.assertEqual("specific change once" in model.prompts[0], size >= 8)
            self.assertEqual(db.kv_get(_KEY), str(size))

    def test_uncited_output_is_a_recorded_refusal_not_a_saved_inference(self) -> None:
        db = _FakeDb(count=6)
        store = _FakeStore()
        payload = json.dumps({"memories": [{
            "content": "Jacob intends to bring a covered cup", "kind": "fact",
            "temporal_type": "future_plan", "event_time": "2026-11-01T20:34:00Z",
        }]})
        with self.assertLogs("app.memory_extractor", level="INFO") as captured:
            count = _build(db, _FakeOllama([payload]), store=store).extract_for_session("s")
        self.assertEqual(count, 0)
        self.assertFalse(store.added)
        self.assertTrue(any("reason=missing_evidence" in line for line in captured.output))

    def test_bootstrap_uses_live_worker_context_with_reasoning_budget(self) -> None:
        from app.core.session.speaking_workers_init_mixin import SpeakingWorkersInitMixin

        source = textwrap.dedent(inspect.getsource(
            SpeakingWorkersInitMixin._init_speaking_workers,
        ))
        constructor = next(
            node for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "MemoryExtractor"
        )
        db = _FakeDb(count=30)
        ollama = _FakeOllama(['{"memories": []}'])
        ollama._think_headroom = 8192
        route = SimpleNamespace(context_window=65536)
        host = SimpleNamespace(
            _chat_db=db,
            _memory_store=_FakeStore(),
            _embedder=_FakeEmbedder(),
            _ollama=ollama,
            _effective_worker_model="m",
            _memory_settings=SimpleNamespace(
                memory_extractor_max_tokens=4096,
                memory_extractor_think=True,
                memory_extractor_min_new=4,
                memory_extractor_max_window=30,
                memory_extractor_context_messages=10,
            ),
            user_display_name="Test User",
            _worker_route_model_ctx=lambda: ("m", route.context_window),
        )
        expression = ast.Expression(body=constructor)
        extractor = eval(
            compile(ast.fix_missing_locations(expression), "<extractor bootstrap>", "eval"),
            {"MemoryExtractor": MemoryExtractor, "self": host},
        )
        self.assertEqual(extractor._context_window(), 65536)
        extractor.extract_for_session("s")
        self.assertEqual(len(ollama.prompts), 1)
        self.assertEqual(db.kv[_KEY], "30")
        route.context_window = 32768
        self.assertEqual(extractor._context_window(), 32768)

    def test_admission_checks_literal_evidence_and_speaker(self) -> None:
        from app.core.memory.memory_admission import admit_memory

        db = _FakeDb()
        user_row = db.append("user", "I prefer tea.")
        assistant_row = db.append("assistant", "You prefer coffee.")
        candidate = {
            "content": "I prefer tea.", "kind": "preference",
            "evidence": [{"message_id": user_row.id, "quote": "I prefer tea."}],
        }
        admitted = admit_memory(candidate, db.rows, session_key="s", writer="extractor")
        self.assertEqual(admitted.provenance, "stated")
        self.assertEqual(admitted.source_message_id, user_row.id)
        candidate["content"] = "I prefer coffee."
        self.assertEqual(
            admit_memory(candidate, db.rows, session_key="s", writer="extractor").provenance,
            "inferred",
        )
        candidate["evidence"] = [{"message_id": assistant_row.id, "quote": assistant_row.content}]
        self.assertFalse(
            admit_memory(candidate, db.rows, session_key="s", writer="extractor").accepted,
        )
        candidate["evidence"] = [{"message_id": user_row.id, "quote": user_row.content}]
        self.assertFalse(
            admit_memory(candidate, db.rows, session_key="other", writer="extractor").accepted,
        )

    def test_a_first_run_seeds_from_the_trailing_window(self) -> None:
        # An install with existing history must not mine from message one.
        db = _FakeDb(count=100)
        ollama = _FakeOllama(['{"memories": []}'])
        _build(db, ollama, max_window_messages=30).extract_for_session("s")
        self.assertIn("line 100", ollama.prompts[0])
        self.assertNotIn("line 70\n", ollama.prompts[0])
        self.assertEqual(db.kv[_KEY], "100")

    def test_b_first_run_below_the_floor_does_nothing(self) -> None:
        db = _FakeDb(count=3)
        ollama = _FakeOllama([])
        _build(db, ollama, min_window_messages=4).extract_for_session("s")
        self.assertEqual(ollama.prompts, [])
        self.assertEqual(db.kv, {})


class WatermarkTests(unittest.TestCase):
    def test_budget_sheds_old_context_before_new_turns(self) -> None:
        db = _FakeDb()
        for _ in range(8):
            db.append(content="old context " + "detail " * 200)
        db.kv[_KEY] = "8"
        for index in range(6):
            db.append(content=f"fresh {index}")
        ollama = _FakeOllama(['{"memories": []}'])
        extractor = _build(
            db, ollama, context_messages=8, think=False,
            max_tokens=256, context_window=lambda: 3200,
        )
        extractor.extract_for_session("s")
        self.assertIn("fresh 0", ollama.prompts[0])
        self.assertIn("fresh 5", ollama.prompts[0])
        self.assertEqual(db.kv[_KEY], "14")

    def test_budgeted_backlog_advances_only_through_included_turns(self) -> None:
        db = _FakeDb()
        for index in range(8):
            db.append(content=f"unique {index}: " + "detail " * 160)
        ollama = _FakeOllama(['{"memories": []}', '{"memories": []}'])
        extractor = _build(
            db, ollama, context_messages=0, think=False,
            max_tokens=256, context_window=lambda: 3200,
        )
        extractor.extract_for_session("s")
        first = int(db.kv[_KEY])
        self.assertGreater(first, 0)
        self.assertLess(first, 8)
        self.assertIn("unique 0:", ollama.prompts[0])
        self.assertNotIn("unique 7:", ollama.prompts[0])
        extractor.extract_for_session("s")
        self.assertGreater(int(db.kv[_KEY]), first)
        self.assertIn(f"unique {first}:", ollama.prompts[1])

    def test_partial_apply_retries_saved_candidates_without_rerunning_model(self) -> None:
        db = _FakeDb()
        for content in ("First useful fact", "Second useful fact", "Other context"):
            db.append("user", content)
            db.append("assistant", "Thanks for telling me.")
        store = _FakeStore()
        ollama = _FakeOllama([_memories("First useful fact", "Second useful fact")])
        extractor = _build(db, ollama, store=store)

        class FlakyEmbedder:
            calls = 0

            def embed(self, text):
                self.calls += 1
                if self.calls == 2:
                    raise RuntimeError("temporary outage")
                return [0.0, 1.0]

        extractor._embedder = FlakyEmbedder()
        self.assertEqual(extractor.extract_for_session("s"), 1)
        self.assertNotIn(_KEY, db.kv)
        self.assertEqual(extractor.extract_for_session("s"), 1)
        self.assertEqual(len(ollama.prompts), 1)
        self.assertEqual(len(store.added), 2)
        self.assertEqual(db.kv[_KEY], "6")
        self.assertEqual(db.kv["memory.extractor.pending:s"], "")

    def test_a_second_run_offers_only_the_new_turns(self) -> None:
        db = _FakeDb(count=20)
        db.kv[_KEY] = "20"
        for _ in range(6):
            db.append()
        ollama = _FakeOllama(['{"memories": []}'])
        _build(db, ollama, context_messages=0).extract_for_session("s")
        prompt = ollama.prompts[0]
        for line in ("line 21", "line 26"):
            self.assertIn(line, prompt)
        self.assertNotIn("line 20", prompt)
        self.assertEqual(db.kv[_KEY], "26")

    def test_b_mined_turns_are_offered_as_context_not_material(self) -> None:
        db = _FakeDb(count=20)
        db.kv[_KEY] = "20"
        for _ in range(6):
            db.append()
        ollama = _FakeOllama(['{"memories": []}'])
        _build(db, ollama, context_messages=4).extract_for_session("s")
        prompt = ollama.prompts[0]
        # Present for reference resolution...
        self.assertIn("line 17", prompt)
        # ...but on the far side of the do-not-extract line.
        self.assertLess(prompt.index("line 17"), prompt.index("line 21"))
        self.assertIn("Do NOT", prompt)
        self.assertIn("Extract ONLY", prompt)

    def test_c_nothing_new_means_no_model_call(self) -> None:
        db = _FakeDb(count=20)
        db.kv[_KEY] = "20"
        ollama = _FakeOllama([])
        _build(db, ollama).extract_for_session("s")
        self.assertEqual(ollama.prompts, [])

    def test_d_too_few_new_turns_waits_rather_than_advancing(self) -> None:
        # An overflow squish drops the summariser's bar to 2. Mining two
        # rows at a time would be the old bug wearing a watermark.
        db = _FakeDb(count=20)
        db.kv[_KEY] = "20"
        db.append()
        db.append()
        ollama = _FakeOllama([])
        _build(db, ollama, min_window_messages=4).extract_for_session("s")
        self.assertEqual(ollama.prompts, [])
        self.assertEqual(db.kv[_KEY], "20")
        # The material is not lost -- it accumulates and goes on the next run.
        for _ in range(2):
            db.append()
        ollama = _FakeOllama(['{"memories": []}'])
        _build(db, ollama, min_window_messages=4, context_messages=0).extract_for_session("s")
        prompt = ollama.prompts[0]
        self.assertIn("line 21", prompt)
        self.assertIn("line 24", prompt)
        self.assertEqual(db.kv[_KEY], "24")

    def test_e_a_turn_is_never_offered_as_material_twice(self) -> None:
        db = _FakeDb(count=6)
        seen: list[set[str]] = []
        for _run in range(4):
            ollama = _FakeOllama(['{"memories": []}'])
            _build(db, ollama, context_messages=0).extract_for_session("s")
            if ollama.prompts:
                body = ollama.prompts[0].split("Extract ONLY")[-1]
                # Match the line *number*, not every digit in the prompt.
                # The loose version collected the ``13`` out of the
                # ``[Aug 13 12:00]`` stamp each transcript line now
                # carries, so it reported a duplicate on every run while
                # the windows were in fact disjoint (1-6, 7-12, 13-18,
                # 19-24) -- a red test guarding a working property, which
                # is worse than no test.
                seen.append(set(re.findall(r"line (\d+)", body)))
            for _ in range(6):
                db.append()
        # Four runs, six new messages each, and no line offered twice.
        flat = [item for s in seen for item in s]
        self.assertEqual(len(flat), len(set(flat)))
        self.assertEqual(len(seen), 4)


class AdvanceRuleTests(unittest.TestCase):
    def test_a_a_failed_call_leaves_the_watermark_alone(self) -> None:
        db = _FakeDb(count=10)
        db.kv[_KEY] = "10"
        for _ in range(6):
            db.append()
        ollama = _FakeOllama([RuntimeError("ollama down")])
        _build(db, ollama).extract_for_session("s")
        self.assertEqual(db.kv[_KEY], "10")

    def test_b_an_unreadable_answer_leaves_the_watermark_alone(self) -> None:
        db = _FakeDb(count=10)
        db.kv[_KEY] = "10"
        for _ in range(6):
            db.append()
        ollama = _FakeOllama(["I'm afraid I can't do that"])
        _build(db, ollama).extract_for_session("s")
        self.assertEqual(db.kv[_KEY], "10")

    def test_c_an_empty_answer_is_a_verdict_and_advances(self) -> None:
        # "Nothing durable in these turns" is a real answer. Re-offering
        # them would ask the same question until the model changed its mind.
        db = _FakeDb(count=10)
        db.kv[_KEY] = "10"
        for _ in range(6):
            db.append()
        ollama = _FakeOllama(['{"memories": []}'])
        _build(db, ollama).extract_for_session("s")
        self.assertEqual(db.kv[_KEY], "16")

    def test_d_a_salvaged_answer_advances(self) -> None:
        db = _FakeDb(count=10)
        db.kv[_KEY] = "10"
        for i in range(6):
            db.append(content="I live in Prague." if i == 0 else None)
        truncated = (
            '{"memories": [{"content": "Jacob lives in Prague", '
            '"kind": "fact", "salience": 0.6, "basis": "reported", "evidence": '
            '[{"message_id": 11, "quote": "I live in Prague."}]}, {"content": "cut off'
        )
        ollama = _FakeOllama([truncated])
        store = _FakeStore()
        _build(db, ollama, store=store).extract_for_session("s")
        self.assertEqual(db.kv[_KEY], "16")
        self.assertEqual(len(store.added), 1)

    def test_e_a_backlog_drains_from_its_front(self) -> None:
        # Taking the newest rows of an oversized backlog would advance the
        # watermark past the middle and abandon everything stepped over.
        db = _FakeDb(count=50)
        db.kv[_KEY] = "10"
        ollama = _FakeOllama(['{"memories": []}'])
        _build(db, ollama, max_window_messages=10, context_messages=0).extract_for_session("s")
        prompt = ollama.prompts[0]
        self.assertIn("line 11", prompt)
        self.assertIn("line 20", prompt)
        self.assertNotIn("line 21", prompt)
        self.assertEqual(db.kv[_KEY], "20")


class KindFallbackTests(unittest.TestCase):
    """A missing label must not default to 'this is about the user'."""

    def test_a_first_person_openers(self) -> None:
        self.assertTrue(_opens_first_person("I have taken up collecting caps."))
        self.assertTrue(_opens_first_person("My favourite is the worn one."))
        self.assertFalse(_opens_first_person("Jacob collects bottle caps."))
        self.assertFalse(_opens_first_person(""))

    def test_b_fallback_reads_the_sentence(self) -> None:
        self.assertEqual(
            _fallback_kind("I have taken up collecting bottle caps."), "self",
        )
        self.assertEqual(
            _fallback_kind("Jacob has taken up collecting caps."), "fact",
        )

    def test_c_unknown_kind_on_a_self_note_stays_a_self_note(self) -> None:
        ext = _build(_FakeDb(), _FakeOllama([]))
        out = ext._validate_entries([
            {"content": "I have started collecting bottle caps.",
             "kind": "aiko_note"},
        ])
        self.assertEqual(out[0]["kind"], "self")

    def test_d_a_self_label_on_a_sentence_about_the_user_is_corrected(self) -> None:
        ext = _build(
            _FakeDb(), _FakeOllama([]),
            user_display_name_provider=lambda: "Jacob",
        )
        out = ext._validate_entries([
            {"content": "Jacob prefers double-checking logs.", "kind": "self"},
        ])
        self.assertEqual(out[0]["kind"], "fact")

    def test_e_a_known_kind_is_left_alone(self) -> None:
        ext = _build(
            _FakeDb(), _FakeOllama([]),
            user_display_name_provider=lambda: "Jacob",
        )
        out = ext._validate_entries([
            {"content": "Jacob likes tea.", "kind": "preference"},
        ])
        self.assertEqual(out[0]["kind"], "preference")

    def test_f_the_generic_fallback_name_never_matches(self) -> None:
        self.assertFalse(
            _opens_about_user("The garden is my favourite place.", "the user"),
        )
        self.assertTrue(_opens_about_user("Jacob likes tea.", "Jacob"))


class ExistingBlockTests(unittest.TestCase):
    def test_tight_window_keeps_collector_output_without_exposing_omitted_links(self):
        def note(mid, text, owner="default", writer="other"):
            return SimpleNamespace(id=mid, content=text, kind="fact", temporal_type="durable",
                                   event_time=None, created_at="2026-08-13T10:00:00+00:00",
                                   metadata={"admission": {"writer": writer}},
                                   source_session=owner + ":s")

        class Store(_FakeStore):
            def list_recent(self, *, limit, pinned_first):
                assert not pinned_first
                return ([note(i, "another account", owner="elsewhere", writer="extractor")
                         for i in range(50, 55)]
                        + [note(i, "short note") for i in range(1, 16)]
                        + [note(40, "last collector output", writer="extractor")])

            def list_top(self, **kwargs):
                return [note(60, "salient " * 2000)]

        db = _FakeDb(count=8)
        ollama = _FakeOllama([])
        worker = _build(db, ollama, Store(), context_window=lambda: 4096,
                        think=False, max_tokens=256)
        with patch("app.core.memory.explicit_revision.prepare_revisions",
                   return_value=([], {})) as revise:
            worker.extract_for_session("s")
        self.assertIn("last collector output", ollama.prompts[0])
        self.assertNotIn("another account", ollama.prompts[0])
        self.assertNotIn("salient", ollama.prompts[0])
        self.assertEqual(set(revise.call_args.args[2]), {40, 1, 2, 3})
        self.assertEqual(db.kv[_KEY], "8")

    def test_a_recent_rows_are_shown_not_just_salient_ones(self) -> None:
        """The rows most at risk of being re-emitted are the newest ones.

        ``list_top`` ranks by salience, and everything the extractor writes
        lands in scratchpad at whatever salience the model guessed -- often
        0.0 -- so a row written four minutes ago was never in the block that
        exists to prevent duplicating it.
        """
        class _Mem:
            def __init__(self, mid, content, salience):
                self.id = mid
                self.content = content
                self.salience = salience
                self.kind = "fact"
                self.created_at = "2026-08-13T10:00:00+00:00"
                self.pinned = False
                self.temporal_type = "durable"
                self.event_time = None

        class _Store(_FakeStore):
            def list_recent(self, limit=50, **_kw):
                return [_Mem(1, "written four minutes ago", 0.0)]

            def list_top(self, limit=50, **_kw):
                return [_Mem(2, "an old salient row", 0.9)]

        db = _FakeDb(count=8)
        ollama = _FakeOllama(['{"memories": []}'])
        _build(db, ollama, store=_Store()).extract_for_session("s")
        prompt = ollama.prompts[0]
        self.assertIn("written four minutes ago", prompt)
        self.assertIn("an old salient row", prompt)

    def test_b_the_two_lists_are_deduplicated(self) -> None:
        class _Mem:
            def __init__(self):
                self.id = 7
                self.content = "the same row from both readers"
                self.salience = 0.9
                self.kind = "fact"
                self.created_at = "2026-08-13T10:00:00+00:00"
                self.pinned = False
                self.temporal_type = "durable"
                self.event_time = None

        class _Store(_FakeStore):
            def list_recent(self, limit=50, **_kw):
                return [_Mem()]

            def list_top(self, limit=50, **_kw):
                return [_Mem()]

        db = _FakeDb(count=8)
        ollama = _FakeOllama(['{"memories": []}'])
        _build(db, ollama, store=_Store()).extract_for_session("s")
        self.assertEqual(
            ollama.prompts[0].count("the same row from both readers"), 1,
        )


class PromptTests(unittest.TestCase):
    def test_a_the_attribution_rule_names_both_sides(self) -> None:
        from app.core.memory.memory_extractor import _build_system_prompt

        prompt = _build_system_prompt("Jacob")
        self.assertIn("Half of this transcript is Aiko talking", prompt)
        self.assertIn("never restate it as a fact about Jacob", prompt)


class DbReaderTests(unittest.TestCase):
    """``get_messages_after`` takes the oldest rows, not the newest."""

    def setUp(self) -> None:
        import tempfile
        import pathlib

        self._dir = tempfile.TemporaryDirectory()
        self.db = ChatDatabase(pathlib.Path(self._dir.name) / "t.db")
        for i in range(20):
            self.db.add_message(
                "s", "user" if i % 2 else "assistant", f"m{i}",
            )

    def tearDown(self) -> None:
        conn = getattr(self.db._local, "conn", None)
        if conn is not None:
            conn.close()
            self.db._local.conn = None
        try:
            self._dir.cleanup()
        except PermissionError:
            pass

    def test_a_returns_rows_after_the_id_oldest_first(self) -> None:
        rows = self.db.get_messages_after("s", after_id=5, limit=4)
        self.assertEqual([r.id for r in rows], [6, 7, 8, 9])

    def test_b_empty_past_the_end(self) -> None:
        self.assertEqual(
            self.db.get_messages_after("s", after_id=999, limit=5), [],
        )

    def test_c_zero_limit_is_empty(self) -> None:
        self.assertEqual(
            self.db.get_messages_after("s", after_id=0, limit=0), [],
        )

    def test_d_scoped_to_the_session(self) -> None:
        self.db.add_message("other", "user", "elsewhere")
        rows = self.db.get_messages_after("other", after_id=0, limit=50)
        self.assertEqual([r.content for r in rows], ["elsewhere"])


if __name__ == "__main__":
    unittest.main()
