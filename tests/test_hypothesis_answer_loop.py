"""L30c end to end: she asked, they answered, what changed?

:mod:`test_hypothesis_resolution` covers what each verdict writes to a
concept. This covers the loop around it -- routing an awaiting cue to the
adjudicator, storing the answer as evidence, and retiring or releasing
the row -- because the ordering against generic stage-B settlement is a
contract that only shows up when the pieces run together.

The one worth naming: ``_resolve_concept_hypotheses`` runs *before*
``_settle_awaiting_cues`` and finishes every ``concept_hypothesis`` row
itself. Generic stage B decides "did they answer?" from topical overlap
alone, so left to it a flat denial would count as a satisfied question
and the belief would carry on unchallenged.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from app.core.concepts.concept_event_store import ConceptEventStore
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import (
    STATE_AWAITING,
    STATE_EXPIRED,
    STATE_PENDING,
    STATE_USED,
    CueStore,
)
from app.core.session.cue_pool_mixin import CuePoolMixin
from app.core.session.post_turn_helpers_mixin import PostTurnHelpersMixin
from scripts.cue_reach_report import _collect_hypothesis_cues, _render_hypotheses


_BELIEF_VEC = np.asarray([1.0, 0.0], dtype=np.float32)
_ORTHOGONAL = np.asarray([0.0, 1.0], dtype=np.float32)


def _json(verdict: str, reason: str = "r") -> str:
    return json.dumps({"verdict": verdict, "restated": "", "reason": reason})


class _FakeOllama:
    def __init__(self, *payloads: str) -> None:
        self._payloads = list(payloads)
        self.calls = 0

    def chat_stream(self, messages, **kwargs):
        self.calls += 1
        raw = self._payloads.pop(0) if self._payloads else _json("unclear")
        value = json.loads(raw)
        value.setdefault("evidence", messages[-1]["content"].split("THEIR REPLY: ")[-1])
        yield json.dumps(value)


class _FakeMemoryStore:
    def __init__(self) -> None:
        self.added: list[str] = []
        self.payloads: list[dict] = []
        self._next_id = 500
        self._by_id: dict[int, Any] = {}

    def add(self, *, content: str, **_kw: Any):
        self.added.append(content)
        self.payloads.append(_kw)
        self._next_id += 1
        row = SimpleNamespace(id=self._next_id, content=content)
        self._by_id[row.id] = row
        return row

    def get(self, memory_id: int):
        return self._by_id.get(int(memory_id))


class _Host(CuePoolMixin, PostTurnHelpersMixin):
    """A SessionController narrowed to what the resolver reaches for."""

    def __init__(
        self,
        *,
        cue_store: CueStore,
        concept_store: ConceptStore,
        event_store: ConceptEventStore,
        ollama: Any,
        enabled: bool = True,
        memory_store: Any = None,
        reply_vec: Any = None,
    ) -> None:
        self._cue_store = cue_store
        self._surfaced_pool_cues: list = []
        self._cue_pool_listeners: list = []
        self._concept_store = concept_store
        self._concept_event_store = event_store
        self._maintenance_client = ollama
        self._effective_worker_model = "worker"
        self._memory_store = memory_store
        self._memory_listeners: list = []
        # Orthogonal to the belief vector unless a test says otherwise:
        # the default is a reply that shares nothing with the hunch.
        vec = _ORTHOGONAL if reply_vec is None else reply_vec
        self._embedder = SimpleNamespace(embed=lambda text: vec)
        self._settings = SimpleNamespace(
            agent=SimpleNamespace(concept_hypothesis_ask_enabled=enabled),
        )
        self._memory_settings = SimpleNamespace(
            concept_hypothesis_deny_penalty=0.25,
            concept_hypothesis_answer_threshold=0.45,
            hypothesis_credence_step=0.2,
            hypothesis_graduate_min_support=2,
            hypothesis_graduate_min_credence=0.7,
        )
        self._hypothesis_store = None
        self._recent_assistant_turns: list = []
        self._prior_assistant_vec = None
        self._hypothesis_scored_ids: set = set()
        self.session_key = "s1"

    def _notify_memory_added(self, memory: Any) -> None:
        pass


class _Fixture(unittest.TestCase):
    LABEL = "Jacob treats walking as thinking time"

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.db_path = Path(tmp.name) / "chat.db"
        self.db = ChatDatabase(self.db_path)
        self.cues = CueStore(self.db)
        self.concepts = ConceptStore(self.db)
        self.events = ConceptEventStore(self.db)
        self.memories = _FakeMemoryStore()
        from app.core.conversation.delivery import DeliveryLedger

        self.delivery = DeliveryLedger(lambda: ("s1", 1))
        token = self.delivery.begin("s1")
        self.ask_id = self.db.add_message("s1", "assistant", "Does walking help you think?")
        self.delivery.finish(token, self.ask_id)
        self.delivery.offer_text(self.ask_id, "screen")
        self.assertTrue(self.delivery.receipt(token, "text_presented", "screen", "screen"))

        self.concept = Concept(
            label=self.LABEL,
            kind="pattern",
            subject="user",
            status="candidate",
            confidence=0.6,
            plasticity=0.5,
            evidence_count=1,
            distinct_source_count=1,
            embedding=np.asarray([1.0, 0.0], dtype=np.float32),
        )
        self.concept.concept_id = self.concepts.add(self.concept)
        # A real edge behind the counter, because the confirm path
        # recounts from ``evidence_of`` rather than incrementing.
        self.concepts.add_edge(
            ConceptEdge(
                src_type="memory",
                src_id="11",
                dst_type="concept",
                dst_id=str(self.concept.concept_id),
                relation="evidence",
                polarity=1,
                strength=1.0,
            )
        )

    def _host(self, *verdicts: str, reason: str = "r", **kw: Any) -> _Host:
        host = _Host(
            cue_store=self.cues,
            concept_store=self.concepts,
            event_store=self.events,
            ollama=_FakeOllama(*[_json(v, reason) for v in verdicts]),
            memory_store=self.memories,
            **kw,
        )
        host.delivery_ledger = lambda: self.delivery
        return host

    def _awaiting_cue(self, *, target_id: int | None = None) -> int:
        cue_id = self.cues.add(
            "concept_hypothesis",
            self.LABEL,
            "you've had a hunch you never checked",
            payload={
                "target_type": "concept",
                "target_id": (
                    self.concept.concept_id if target_id is None else target_id
                ),
                "label": self.LABEL,
                "ask_verified": True,
                "asked_message_id": self.ask_id,
                "asked_text": "Does walking help you think?",
                "kind": "pattern",
                "subject": "user",
                "importance": 0.8,
            },
            embedding=_BELIEF_VEC,
        )
        self.cues.mark_surfaced(cue_id)
        self.cues.mark_asked(cue_id)
        return cue_id

    def _state(self, cue_id: int) -> str:
        return next(r.state for r in self.cues.list_for_user() if r.id == cue_id)

    def _reload(self) -> Concept:
        self.concepts.load_all()
        return self.concepts.get(self.concept.concept_id)


class SettledVerdictTests(_Fixture):
    def test_legacy_unverified_ask_cannot_write_evidence(self) -> None:
        cue_id = self._awaiting_cue()
        self.cues.patch_payload(cue_id, {
            "ask_verified": False, "asked_text": "Walking helps you think. I will join you.",
        })
        host = self._host("CONFIRM")
        host._resolve_concept_hypotheses(user_text="yes, definitely")
        self.assertEqual(host._maintenance_client.calls, 0)
        self.assertEqual(self.memories.added, [])
        self.assertEqual(self._reload().distinct_source_count, 1)
        self.assertEqual(self.cues.get(cue_id).used_evidence, "unverified_ask")

    def test_answer_feedback_preserves_original_event_with_unknown_delivery(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        host.delivery_ledger = None
        event = {
            "session_id": "s1", "user_message_id": 41,
            "observed_at": "2026-09-01T10:00:00+00:00",
        }
        host._resolve_concept_hypotheses(user_text="Walking gives me thinking time.",
                                         answer_event=event)
        feedback = self.cues.get(cue_id).payload["feedback"]
        self.assertEqual(feedback[-2]["state"], "accepted_answer")
        self.assertEqual(feedback[-2]["delivery"],
                         {"status": "unknown", "question_delivery": "unknown"})
        self.assertEqual(feedback[-1]["state"], "update_applied")
        self.assertEqual(feedback[-1]["observed_at"], event["observed_at"])
        self.assertEqual(feedback[-1]["user_message_id"], 41)

    def test_played_greeting_cannot_make_yes_confirm_an_interrupted_question(self):
        from app.core.conversation.delivery import DeliveryLedger

        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        self.delivery = DeliveryLedger(lambda: ("s1", 1))
        token = self.delivery.begin("s1")
        self.delivery.set_spoken_context(token, "It's good to see you.")
        greeting = self.delivery.offer_audio("speaker")
        self.delivery.end_audio(greeting)
        self.delivery.receipt(greeting, "played", "speaker", "speaker")
        self.delivery.set_spoken_context(token, "Does walking help you think?")
        self.delivery.offer_audio("speaker")
        self.delivery.cancel_audio()
        self.delivery.finish(token, self.ask_id, aborted=True)

        host._resolve_concept_hypotheses(user_text="Yes.")
        self.assertEqual(host._maintenance_client.calls, 0)
        self.assertEqual(self.memories.added, [])
        self.assertEqual(self._state(cue_id), STATE_AWAITING)
        feedback = self.cues.get(cue_id).payload["feedback"][-1]
        self.assertEqual(feedback["state"], "question_delivery_unknown")
        self.assertEqual(feedback["delivery"]["status"], "reported")
        self.assertEqual(feedback["delivery"]["question_delivery"], "unknown")

        host._resolve_concept_hypotheses(user_text="Walking gives me thinking time.")
        self.assertEqual(self._state(cue_id), STATE_USED)
        self.assertEqual(self._reload().distinct_source_count, 2)

    def test_a_confirm_grounds_the_belief_and_retires_the_cue(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        host._resolve_concept_hypotheses(user_text="yeah, pretty much always")

        self.assertEqual(self._state(cue_id), STATE_USED)
        self.assertEqual(self._reload().distinct_source_count, 2)

    def test_bare_agreement_cannot_choose_between_presented_questions(self):
        cue = self._awaiting_cue()
        self.cues.patch_payload(cue, {"competing_question": True})
        host = self._host("CONFIRM")
        host._resolve_concept_hypotheses(user_text="Definitely.")
        self.assertEqual(host._maintenance_client.calls, 0)
        self.assertEqual(self._state(cue), STATE_AWAITING)
        self.assertEqual(self.memories.added, [])

    def test_a_deny_lowers_conviction_and_retires_the_cue(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("DENY")
        host._resolve_concept_hypotheses(user_text="no, not really at all")

        self.assertEqual(self._state(cue_id), STATE_USED)
        self.assertLess(self._reload().confidence, 0.6)

    def test_a_correct_also_spends_the_question(self) -> None:
        # She asked and got a real answer. That the answer re-worded the
        # belief rather than settling it does not buy a second ask.
        cue_id = self._awaiting_cue()
        host = self._host("CORRECT")
        host._resolve_concept_hypotheses(
            user_text="close -- it's more that I hate sitting still"
        )
        self.assertEqual(self._state(cue_id), STATE_USED)

    def test_the_answer_is_stored_with_the_question_for_context(self) -> None:
        # "yeah, pretty much" means nothing on its own, and this row has
        # to stand as evidence long after the question is forgotten.
        self._awaiting_cue()
        host = self._host("CONFIRM")
        host._resolve_concept_hypotheses(user_text="yeah, pretty much")

        self.assertEqual(len(self.memories.added), 1)
        stored = self.memories.added[0]
        self.assertNotIn(self.LABEL, stored)
        self.assertIn("yeah, pretty much", stored)
        receipt = self.memories.payloads[0]["metadata"]["hypothesis_answer"]
        self.assertEqual(receipt["question"], "Does walking help you think?")
        self.assertEqual(receipt["proposed_statement"], self.LABEL)

    def test_each_verdict_leaves_a_concept_event(self) -> None:
        self._awaiting_cue()
        self._host("DENY")._resolve_concept_hypotheses(user_text="no, never")

        types = [e.event_type for e in self.events.list(limit=5)]
        self.assertIn("hypothesis_denied", types)


class UnclearTests(_Fixture):
    def test_a_dodge_changes_nothing_about_the_belief(self) -> None:
        self._awaiting_cue()
        host = self._host("UNCLEAR")
        host._resolve_concept_hypotheses(
            user_text="ha, wouldn't you like to know"
        )

        self.assertAlmostEqual(self._reload().confidence, 0.6)
        self.assertEqual(self.memories.added, [])

    def test_a_dodge_drops_the_hunch_rather_than_re_asking(self) -> None:
        # ``max_asks=1``, and reaching ``awaiting`` already spent it.
        # Pressing someone twice on whether a guess about them is true
        # reads as doubting their first answer.
        cue_id = self._awaiting_cue()
        host = self._host("UNCLEAR")
        host._resolve_concept_hypotheses(user_text="Walking? Maybe, who knows.")

        self.assertEqual(self._state(cue_id), STATE_EXPIRED)
        row = next(r for r in self.cues.list_for_user() if r.id == cue_id)
        self.assertEqual(row.used_evidence, "max_asks/model_unclear")

    def test_model_explanation_is_not_used_as_an_expire_category(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("UNCLEAR", reason="reply changes topic")
        host._resolve_concept_hypotheses(user_text="Walking? Maybe, who knows.")

        row = next(r for r in self.cues.list_for_user() if r.id == cue_id)
        self.assertEqual(row.used_evidence, "max_asks/model_unclear")

    def test_a_hunch_with_asks_to_spare_would_be_released(self) -> None:
        # Guards the shared shape rather than live behaviour: the release
        # arm is unreachable at ``max_asks=1``, and raising the policy
        # should be a one-line change rather than a rewrite.
        cue_id = self._awaiting_cue()
        row = next(r for r in self.cues.list_for_user() if r.id == cue_id)
        row.ask_count = 0
        self._host()._release_unanswered_hypothesis(self.cues, row, "dodged")

        self.assertEqual(self._state(cue_id), STATE_PENDING)

    def test_a_paraphrased_answer_survives_the_gate(self) -> None:
        # Long, on-subject, and sharing no content word with the belief.
        # Lexical overlap alone would discard it; the reply vector is
        # embedded precisely so the semantic half can rescue it.
        self._awaiting_cue()
        host = self._host("CONFIRM", reply_vec=_BELIEF_VEC)
        host._resolve_concept_hypotheses(
            user_text=(
                "Completely -- the pavement is where anything resembling a "
                "coherent plan tends to assemble itself, unhelpfully far "
                "from any means of writing the thing down."
            )
        )
        self.assertEqual(host._maintenance_client.calls, 1)

    def test_an_off_subject_reply_costs_no_llm_call(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        host._resolve_concept_hypotheses(
            user_text=(
                "So the deployment finally went through last night after we "
                "rebuilt the image and re-ran the whole migration by hand."
            )
        )
        self.assertEqual(host._maintenance_client.calls, 0)
        self.assertAlmostEqual(self._reload().confidence, 0.6)
        self.assertEqual(self._state(cue_id), STATE_AWAITING)

    def test_an_off_subject_reply_is_not_a_second_ask(self) -> None:
        """Listening longer is not re-asking. Stage B must not expire it."""
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        off = (
            "So the deployment finally went through last night after we "
            "rebuilt the image and re-ran the whole migration by hand."
        )
        host._resolve_concept_hypotheses(user_text=off)
        host._settle_awaiting_cues(user_text=off)
        self.assertEqual(self._state(cue_id), STATE_AWAITING)

    def test_partial_observation_neither_settles_nor_spends_another_ask(self):
        cue_id = self._awaiting_cue()
        host = self._host("PARTIAL", "CONFIRM")
        host._resolve_concept_hypotheses(user_text="Yes, I go walking.")
        self.assertEqual(self._state(cue_id), STATE_AWAITING)
        self.assertEqual(self._reload().distinct_source_count, 1)
        self.assertEqual(self.memories.added, [])
        host._resolve_concept_hypotheses(user_text="Walking gives me thinking time.")
        self.assertEqual(self._state(cue_id), STATE_USED)
        self.assertEqual(self.cues.get(cue_id).ask_count, 1)
        self.assertEqual(self._reload().distinct_source_count, 2)
        self.assertEqual(len(self.memories.added), 1)
        self.assertEqual(self.memories.payloads[0]["metadata"]["hypothesis_answer"]["question"], "")

    def test_a_later_on_subject_answer_still_lands(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        host._resolve_concept_hypotheses(
            user_text=(
                "So the deployment finally went through last night after we "
                "rebuilt the image and re-ran the whole migration by hand."
            )
        )
        host._resolve_concept_hypotheses(user_text="Yeah, pretty much always.")
        self.assertEqual(self._state(cue_id), STATE_AWAITING)
        self.assertEqual(host._maintenance_client.calls, 0)
        self.assertEqual(self.memories.added, [])
        host._resolve_concept_hypotheses(user_text="Walking gives me thinking time.")
        self.assertEqual(self._state(cue_id), STATE_USED)
        self.assertEqual(self._reload().distinct_source_count, 2)
        receipt = self.memories.payloads[-1]["metadata"]["hypothesis_answer"]
        self.assertEqual(receipt["mode"], "observation")
        self.assertEqual(receipt["question"], "")

    def test_three_off_subject_turns_retire_the_hunch(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        off = (
            "So the deployment finally went through last night after we "
            "rebuilt the image and re-ran the whole migration by hand."
        )
        host._resolve_concept_hypotheses(user_text=off)
        host._resolve_concept_hypotheses(user_text=off)
        self.assertEqual(self._state(cue_id), STATE_AWAITING)
        host._resolve_concept_hypotheses(user_text=off)
        self.assertEqual(self._state(cue_id), STATE_EXPIRED)
        row = next(r for r in self.cues.list_for_user() if r.id == cue_id)
        self.assertEqual(row.used_evidence, "max_asks/awaiting_timeout")

    def test_a_day_old_hold_also_times_out(self) -> None:
        from datetime import timedelta

        from app.core.infra import timephrase

        cue_id = self._awaiting_cue()
        old = (timephrase.utcnow() - timedelta(hours=25)).isoformat()
        self.cues._update(cue_id, "last_asked_at = ?", (old,))
        host = self._host("CONFIRM")
        host._resolve_concept_hypotheses(
            user_text=(
                "So the deployment finally went through last night after we "
                "rebuilt the image and re-ran the whole migration by hand."
            )
        )
        self.assertEqual(self._state(cue_id), STATE_EXPIRED)

    def test_a_missing_classifier_keeps_listening(self) -> None:
        cue_id = self._awaiting_cue()
        host = _Host(
            cue_store=self.cues,
            concept_store=self.concepts,
            event_store=self.events,
            ollama=None,
            memory_store=self.memories,
        )
        host._effective_worker_model = "worker"
        host._resolve_concept_hypotheses(user_text="yeah, kind of")
        self.assertEqual(self._state(cue_id), STATE_AWAITING)


class HypothesisReportTests(unittest.TestCase):
    def test_legacy_explanations_do_not_fragment_expire_reasons(self) -> None:
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.execute(
            "CREATE TABLE cue_pool (cue_type TEXT, state TEXT, used_evidence TEXT)"
        )
        conn.executemany(
            "INSERT INTO cue_pool VALUES ('concept_hypothesis', 'expired', ?)",
            [
                ("max_asks/model_unclear",),
                ("max_asks/Reply changes the subject",),
                ("Reply does not address the guess",),
                ("max_surfacings/none:0.42",),
                ("ttl",),
                ("stale_target",),
            ],
        )

        report = _collect_hypothesis_cues(conn)
        self.assertEqual(
            report["expire_reasons"],
            {
                "legacy_unclassified": 1,
                "legacy_unclear": 1,
                "max_surfacings": 1,
                "model_unclear": 1,
                "stale_target": 1,
                "ttl": 1,
            },
        )

    def test_unscored_ask_does_not_claim_the_user_answered(self) -> None:
        report = _render_hypotheses({
            "bars": {"min_support": 2, "min_credence": 0.7, "ttl_hours": 336},
            "total": 1,
            "by_status": {"open": 1},
            "asked": 1,
            "asked_with_verdict": 0,
            "verdicts": 0,
            "graduated": 0,
            "cues": {},
            "parked": [],
            "asked_unclassified": [],
        })
        self.assertIn("whether the user answered is unknown", report)


class OwnershipTests(_Fixture):
    def test_it_leaves_no_row_for_the_generic_matcher(self) -> None:
        # The ordering contract: every awaiting row of this type reaches
        # a terminal state or a release here, so stage B -- which reads
        # topical overlap and would score a denial as a satisfied
        # question -- never sees one. Off-subject holds stay awaiting on
        # purpose; stage B skips this type rather than finishing them.
        self._awaiting_cue()
        self._awaiting_cue()
        host = self._host("CONFIRM", "UNCLEAR")
        host._resolve_concept_hypotheses(user_text="yes, that's about right")

        self.assertEqual(
            self.cues.in_state(STATE_AWAITING, cue_type="concept_hypothesis"),
            [],
        )

    def test_a_deleted_target_concept_is_survivable(self) -> None:
        cue_id = self._awaiting_cue(target_id=99999)
        host = self._host("CONFIRM")
        host._resolve_concept_hypotheses(user_text="yes, definitely")

        self.assertEqual(self._state(cue_id), STATE_EXPIRED)
        self.assertEqual(self.cues.get(cue_id).used_evidence, "stale_target")
        self.assertEqual(host._maintenance_client.calls, 0)
        self.assertEqual(self.memories.added, [])

    def test_relabel_during_adjudication_cannot_attach_the_answer(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        chat = host._maintenance_client.chat_stream

        def relabel(*args, **kwargs):
            self.concept.label = "Jacob enjoys walking for exercise"
            self.concepts.update(self.concept)
            yield from chat(*args, **kwargs)

        host._maintenance_client.chat_stream = relabel
        host._resolve_concept_hypotheses(user_text="yes, definitely")

        self.assertEqual(self.cues.get(cue_id).used_evidence, "stale_target")
        self.assertEqual(self._reload().distinct_source_count, 1)
        self.assertEqual(self.memories.added, [])

    def test_revised_support_during_answer_embedding_cannot_attach_the_answer(self) -> None:
        self.db.execute_commit(
            "INSERT INTO memories (id, content, kind, embedding, created_at, confidence) "
            "VALUES (11, 'Walking helps me think.', 'fact', ?, '2026-10-01', 0.9)",
            (_BELIEF_VEC.tobytes(),),
        )
        self.concepts.dependencies.add(self.concept.concept_id, [[("memory", "11")]])
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        reply = "yes, definitely"

        def embed(text):
            if text != reply:
                self.db.execute_commit("DELETE FROM memories WHERE id=11")
            return _BELIEF_VEC

        host._embedder.embed = embed
        host._resolve_concept_hypotheses(user_text=reply)

        self.assertEqual(self.cues.get(cue_id).used_evidence, "stale_target")
        self.assertEqual(self._reload().distinct_source_count, 1)
        self.assertEqual(self.memories.added, [])

    def test_promotion_during_answer_embedding_preserves_the_active_status(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        reply = "yes, definitely"

        def embed(text):
            if text != reply:
                self.concepts.update(replace(self._reload(), status="active"))
            return _BELIEF_VEC

        host._embedder.embed = embed
        host._resolve_concept_hypotheses(user_text=reply)

        self.assertEqual(self._state(cue_id), STATE_USED)
        self.assertEqual(self._reload().status, "active")
        self.assertEqual(self._reload().distinct_source_count, 2)

    def test_a_missing_memory_store_downgrades_a_confirm(self) -> None:
        # A confirm with nothing to attach must not claim a source it
        # does not have.
        self._awaiting_cue()
        host = _Host(
            cue_store=self.cues,
            concept_store=self.concepts,
            event_store=self.events,
            ollama=_FakeOllama(_json("CONFIRM")),
            memory_store=None,
        )
        host._resolve_concept_hypotheses(user_text="yes, always")
        self.assertEqual(self._reload().distinct_source_count, 1)

    def test_the_master_switch_leaves_everything_alone(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM", enabled=False)
        host._resolve_concept_hypotheses(user_text="yes, always")

        self.assertEqual(self._state(cue_id), STATE_AWAITING)
        self.assertEqual(host._maintenance_client.calls, 0)

    def test_no_concept_graph_is_a_no_op(self) -> None:
        cue_id = self._awaiting_cue()
        host = self._host("CONFIRM")
        host._concept_store = None
        host._resolve_concept_hypotheses(user_text="yes, always")
        self.assertEqual(self._state(cue_id), STATE_AWAITING)

    def test_nothing_awaiting_costs_nothing(self) -> None:
        host = self._host("CONFIRM")
        host._resolve_concept_hypotheses(user_text="yes, always")
        self.assertEqual(host._maintenance_client.calls, 0)


class AmbientListenTests(_Fixture):
    """H44: a second confirmation that is not a second ask."""

    STATEMENT = "Jacob treats walking as thinking time"

    def _invented(self, *, asked: int, support: int, credence: float = 0.7):
        from app.core.concepts.hypothesis_store import Hypothesis, HypothesisStore

        store = HypothesisStore(self.db)
        row = Hypothesis(
            statement=self.STATEMENT,
            kind="pattern",
            subject="user",
            status="supported" if support else "open",
            credence=credence,
            support_count=support,
            asked_count=asked,
            embedding=_BELIEF_VEC,
        )
        store.add(row)
        return store, row

    def _awaiting_invented(self, row):
        cue_id = self.cues.add(
            "concept_hypothesis",
            self.STATEMENT,
            "hunch",
            payload={
                "target_type": "hypothesis",
                "target_id": row.hypothesis_id,
                "label": self.STATEMENT,
                "ask_verified": True,
                "asked_message_id": self.ask_id,
                "asked_text": "Does walking help you think?",
            },
            embedding=_BELIEF_VEC,
        )
        self.cues.mark_surfaced(cue_id)
        self.cues.mark_asked(cue_id)

    def _answer_event(self, host, text):
        mid = self.db.add_message(host.session_key, "user", text)
        return {"user_message_id": mid, "session_id": host.session_key,
                "observed_at": self.db.get_message_row(mid).created_at}

    def _started_answer_loop(self):
        from app.core.memory.memory_store import MemoryStore

        store, row = self._invented(asked=1, support=0)
        host = self._host("CONFIRM", "CONFIRM", "CONFIRM")
        host._chat_db = self.db
        host._memory_store = MemoryStore(self.db_path)
        self.addCleanup(host._memory_store.close)
        host._hypothesis_store = store
        self._awaiting_invented(row)
        reply = "Walking is when I do my thinking."
        first = self._answer_event(host, reply)
        host._resolve_concept_hypotheses(user_text=reply, answer_event=first)
        self.assertEqual(store.get(row.hypothesis_id).support_count, 1)
        host._hypothesis_scored_ids.clear()
        return host, row, first

    def test_later_correction_revises_only_the_claim_and_keeps_the_next_story_out(self):
        host, row, _ = self._started_answer_loop()
        old_memory_id = row.answer_memory_ids[0]
        quote = "Walking gives me thinking time only when I go alone."
        reply = quote + " My friend got the part in the play!"
        host._maintenance_client = _FakeOllama(json.dumps(
            {"verdict": "correct", "evidence": quote, "restated": "A different model gloss."}))
        host._listen_supported_hypotheses(user_text=reply, answer_event=self._answer_event(
            host, reply))
        host._hypothesis_store.load_all()
        revised = host._hypothesis_store.get(row.hypothesis_id)
        self.assertEqual(revised.statement, quote)
        self.assertEqual((revised.status, revised.support_count, revised.asked_count),
                         ("open", 0, 1))
        self.assertEqual(revised.answer_memory_ids, [])
        receipt = host._memory_store.get(revised.quality["correction_memory_id"])
        self.assertEqual(receipt.metadata["hypothesis_answer"]["evidence"], quote)
        self.assertIsNotNone(host._memory_store.get(old_memory_id))

    def test_direct_correction_can_end_before_the_next_story(self):
        store, row = self._invented(asked=1, support=0)
        self._awaiting_invented(row)
        quote = "Only on the walk home. In the morning I listen to music."
        reply = "Not quite. " + quote + " My sister just got the lead!"
        host = self._host(reply_vec=_BELIEF_VEC)
        host._hypothesis_store = store
        host._maintenance_client = _FakeOllama(json.dumps({
            "verdict": "correct", "evidence": quote, "restated": "Walking clears the mind."}))
        host._resolve_concept_hypotheses(user_text=reply)
        self.assertEqual(store.get(row.hypothesis_id).statement, quote)
        receipt = self.memories.payloads[-1]["metadata"]["hypothesis_answer"]
        self.assertEqual((receipt["mode"], receipt["evidence"]), ("direct", quote))

    def test_an_asked_support_graduates_on_a_later_echo(self) -> None:
        from app.core.concepts.hypothesis_store import (
            STATUS_GRADUATED,
            STATUS_MERGED,
        )

        host, row, _first = self._started_answer_loop()
        reply = "Walking does help me think things through."
        host._listen_supported_hypotheses(user_text=reply,
                                          answer_event=self._answer_event(host, reply))

        after = host._hypothesis_store.get(row.hypothesis_id)
        self.assertEqual(after.support_count, 2)
        self.assertIn(after.status, (STATUS_GRADUATED, STATUS_MERGED))
        self.assertFalse(after.is_live)

    def test_edited_first_answer_cannot_graduate_with_the_next_answer(self) -> None:
        host, row, first = self._started_answer_loop()
        chat = host._maintenance_client.chat_stream

        def edit_first_reply(*args, **kwargs):
            self.db.execute_commit("UPDATE messages SET content=? WHERE id=?",
                                   ("Walking is just exercise for me.", first["user_message_id"]))
            yield from chat(*args, **kwargs)

        host._maintenance_client.chat_stream = edit_first_reply
        reply = "Walking gives me space to think."
        host._listen_supported_hypotheses(user_text=reply,
                                          answer_event=self._answer_event(host, reply))
        self.assertTrue(host._hypothesis_store.get(row.hypothesis_id).is_live)

        host._maintenance_client.chat_stream = chat
        host._hypothesis_scored_ids.clear()
        reply = "I did my thinking while walking again."
        host._listen_supported_hypotheses(user_text=reply,
                                          answer_event=self._answer_event(host, reply))
        self.assertFalse(host._hypothesis_store.get(row.hypothesis_id).is_live)

    def test_replaying_the_first_answer_does_not_supply_new_support_for_graduation(self) -> None:
        host, row, first = self._started_answer_loop()
        reply = self.db.get_message_row(first["user_message_id"]).content
        host._listen_supported_hypotheses(user_text=reply, answer_event=first)
        self.assertTrue(host._hypothesis_store.get(row.hypothesis_id).is_live)
        self.assertEqual(row.support_count, 1)
        self.assertEqual(host._maintenance_client.calls, 1)

    def test_a_never_asked_row_is_not_ambient_scored(self) -> None:
        store, row = self._invented(asked=0, support=1, credence=0.7)
        host = self._host("CONFIRM")
        host._hypothesis_store = store
        host._listen_supported_hypotheses(user_text="yeah, that's still true")

        after = store.get(row.hypothesis_id)
        self.assertEqual(after.support_count, 1)
        self.assertEqual(host._maintenance_client.calls, 0)

    def test_the_same_reply_is_not_counted_twice(self) -> None:
        """The ask-resolver's CONFIRM must not also be the ambient one."""
        store, row = self._invented(asked=1, support=0, credence=0.5)
        self._awaiting_invented(row)
        host = self._host("CONFIRM")
        host._hypothesis_store = store
        host._hypothesis_scored_ids = set()
        host._resolve_concept_hypotheses(user_text="yeah, pretty much always")
        host._listen_supported_hypotheses(user_text="yeah, pretty much always")

        after = store.get(row.hypothesis_id)
        self.assertEqual(after.support_count, 1)
        self.assertNotEqual(after.status, "graduated")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
