"""Tests for the L23 follow-on communication-style concepts.

Covers the full vertical slice:

* the ``communication_style_evidence_gate`` -- the boundary-like single-anchor
  OVERRIDE (a 1-source line promotes even when the caller floors ``min_sources``
  higher) plus the age/confidence floors that still apply,
* the ``communication_style`` kind registration + medium plasticity + relevance
  routing (NOT ``profile_block``, NOT on the always-on core lane),
* the ``_run_comm_style_pass`` worker pass for user AND aiko (single deliberate
  anchor seeds a line, dirty-tracking no-op, digest-shift re-fire, and the
  ``communication_style_synthesis_enabled`` switch),
* ``_build_style_digest`` (K13 labels + profile field; empty when absent),
* the shared ``propose_communication_style`` composition rule (>=1 anchor OR
  >=2 clusters), digest-as-guidance-not-evidence, and the user/aiko voice,
* the soft delivery-style rendering header.
"""
from __future__ import annotations

import types
import unittest

from app.core.concepts.concept_kinds import (
    DEFAULT_SURFACE_WEIGHTS,
    core_lane_kinds,
    get_kind,
    kinds_for_target,
)
from app.core.concepts.concept_lifecycle import (
    communication_style_evidence_gate,
)
from app.core.concepts.proposers import ExistingConcept, ProposerContext
from app.core.concepts.proposers.communication_style_aiko import (
    propose_communication_style_aiko,
)
from app.core.concepts.proposers.communication_style_user import (
    propose_communication_style_user,
)

from tests.test_concept_synthesis_worker import (
    ClusterStub,
    MemStub,
    WorkerHarness,
)


# ── gate + registry ─────────────────────────────────────────────────────


class GateAndRegistryTests(unittest.TestCase):
    def test_single_anchor_promotes(self) -> None:
        self.assertTrue(
            communication_style_evidence_gate(
                distinct_source_count=1, age_days=1.0, confidence=0.7,
                min_sources=2, min_age_days=0.0, min_confidence=0.0,
            )
        )

    def test_source_floor_is_overridden_not_maxed(self) -> None:
        # A higher caller min_sources does NOT block a 1-source style line.
        self.assertTrue(
            communication_style_evidence_gate(
                distinct_source_count=1, age_days=1.0, confidence=0.7,
                min_sources=5, min_age_days=0.0, min_confidence=0.0,
            )
        )

    def test_age_and_confidence_floors_still_bite(self) -> None:
        self.assertFalse(  # age below the 0.5 floor
            communication_style_evidence_gate(
                distinct_source_count=1, age_days=0.2, confidence=0.9,
                min_sources=1, min_age_days=0.0, min_confidence=0.0,
            )
        )
        self.assertFalse(  # confidence below the 0.65 floor
            communication_style_evidence_gate(
                distinct_source_count=1, age_days=1.0, confidence=0.5,
                min_sources=1, min_age_days=0.0, min_confidence=0.0,
            )
        )

    def test_caller_confidence_floor_still_applies_when_higher(self) -> None:
        self.assertFalse(
            communication_style_evidence_gate(
                distinct_source_count=1, age_days=1.0, confidence=0.7,
                min_sources=1, min_age_days=0.0, min_confidence=0.8,
            )
        )

    def test_registry(self) -> None:
        kind = get_kind("communication_style")
        self.assertIsNotNone(kind)
        self.assertEqual(kind.subject, "user")
        self.assertEqual(kind.evidence_model, "set")
        self.assertAlmostEqual(kind.plasticity_default, 0.4)
        self.assertIs(
            kind.promotion_gate, communication_style_evidence_gate
        )

    def test_not_core_lane_and_not_profile_block(self) -> None:
        # A style line surfaces only when its context is live -> relevance path,
        # never pinned every turn and never a user-profile fact.
        self.assertNotIn(
            "communication_style", {k.name for k in core_lane_kinds()}
        )
        self.assertFalse(get_kind("communication_style").core_always_on)
        self.assertNotIn(
            "communication_style", kinds_for_target("profile_block")
        )

    def test_surface_weights_opt_in(self) -> None:
        w = get_kind("communication_style").surface_weights
        self.assertNotEqual(w, DEFAULT_SURFACE_WEIGHTS)
        self.assertGreater(w.stability, 0.0)
        self.assertGreater(w.activation, 0.0)


# ── worker comm-style pass ───────────────────────────────────────────────


def _user_cluster(rep: int = 100) -> ClusterStub:
    return ClusterStub(
        rep=rep, summary="programming help", size=12,
        kinds=("fact", "preference", "event"),
    )


def _user_style_responder(system, user):
    if "communication-style" in system and "FIRST PERSON" not in system:
        return {"concepts": [{
            "label": "Go deep with examples when Jacob asks about code",
            "evidence_memory_ids": [500],
            "rationale": "he asked for detailed code explanations",
            "confidence": 0.7,
        }]}
    return {"concepts": []}


def _aiko_style_responder(system, user):
    if "communication-style" in system and "FIRST PERSON" in system:
        return {"concepts": [{
            "label": "I keep it short and dry in casual back-and-forth",
            "evidence_memory_ids": [600],
            "rationale": "a delivery choice she made",
            "confidence": 0.7,
        }]}
    return {"concepts": []}


class CommStylePassTests(unittest.TestCase):
    def test_reported_preferences_reach_context_and_same_scope_correction(self) -> None:
        from datetime import timedelta
        from unittest.mock import patch

        import numpy as np

        from app.core.concepts.concept_lifecycle_worker import ConceptLifecycleWorker
        from app.core.concepts.concept_view import ConceptView
        from app.core.concepts.proposers.communication_style_user import SPEC
        from app.core.infra import timephrase
        from app.core.memory.memory_admission import admit_memory
        from app.core.memory.memory_store import MemoryStore
        from tests.test_context_budget import RegionBuilderTests

        replies = []
        h = WorkerHarness(lambda system, user: {"concepts": replies}, clusters=[],
                          self_memories=[], user_id_provider=lambda: "u")
        vectors = {"One short step": [1, 1, 0, 0], "A worked example": [1, 0, 1, 0],
                   "Compact checklist": [1, 0, 0, 1]}
        h.worker._embedder = types.SimpleNamespace(
            embed=lambda text: np.array(vectors.get(text, [1, 0, 0, 0]), dtype=np.float32),
        )
        memories = MemoryStore(h.path)
        h.worker._memory_store = memories
        now = timephrase.utcnow()
        h.worker._clock = lambda: now
        h.worker._memory_settings.concept_promote_min_age_days = 0.0
        lifecycle = ConceptLifecycleWorker(
            concept_store=h.store, memory_settings=h.worker._memory_settings,
            agent_settings=h.worker._agent_settings, concept_event_store=h.events,
            clock=lambda: now,
        )

        def remember(content, *, session="u:chat", source=None, quote=None, basis="reported"):
            original = source or content
            mid = h.db.add_message(session, "user", original)
            admission = admit_memory({
                "content": content, "kind": "preference", "basis": basis,
                "evidence": [{"message_id": mid, "quote": quote or content}],
            }, [h.db.get_message_row(mid)], session_key=session, writer="extractor")
            self.assertTrue(admission.accepted)
            return memories.add(
                content, "preference", h.worker._embedder.embed(content),
                source_session=session, source_message_id=admission.source_message_id,
                metadata=admission.metadata, provenance=admission.provenance, skip_dedupe=True,
            )

        def proposal(memory, context, qualifier, label):
            return {"label": label, "confidence": 0.94, "evidence_memory_ids": [memory.id],
                    "applicability": {"contexts": [
                        {"name": context, "memory_id": memory.id, "quote": qualifier},
                    ]}}

        troubleshoot = remember("While troubleshooting, Robin prefers one short step at a time.",
                                source="When troubleshooting, give me one short step at a time.",
                                quote="When troubleshooting, give me one short step at a time.")
        learning = remember("While learning, give me a worked example.")
        quoted = remember("While learning, talk like a pirate.",
                          source='Someone wrote "While learning, talk like a pirate."')
        outsider = remember("While learning, write in rhyme.", session="other:chat")
        inferred = remember("While learning, I might prefer one sentence.", basis="inferred")
        broadened = remember("While learning, write in rhyme.",
                             source="When painting, write in rhyme.",
                             quote="When painting, write in rhyme.")
        replies[:] = [
            proposal(troubleshoot, "troubleshooting", "When troubleshooting", "One short step"),
            proposal(learning, "learning", "While learning", "A worked example"),
            proposal(quoted, "learning", "While learning", "Talk like a pirate"),
            proposal(outsider, "learning", "While learning", "Write in rhyme"),
            proposal(inferred, "learning", "While learning", "Use one sentence"),
            proposal(broadened, "learning", "While learning", "Rhyme while learning"),
            {"label": "Always use a worked example", "evidence_memory_ids": [learning.id]},
        ]

        host, _ = RegionBuilderTests()._host()
        host._rag_retriever.candidates = lambda *args, **kwargs: []
        host._embedder = h.worker._embedder
        host._concept_store = h.store
        host._memory_store = memories
        host._settings = types.SimpleNamespace(
            agent=types.SimpleNamespace(question_balance_enabled=False),
        )

        def surfaced(text):
            region = host.build_relevant_context(
                user_text=text, recent_turns=[], session_key="u:chat", budget_tokens=2000,
            )
            self.assertFalse(region.concept_trace.get("hypotheses", {}).get("surfaced"))
            return {item["concept_id"] for item in region.concept_trace["surfaced"]}

        with patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS", (SPEC,)):
            h.worker.run()
            rows = {row.label: row for row in h.store.list_by(kind="communication_style")}
            self.assertEqual(set(rows), {"One short step", "A worked example"})
            old = rows["One short step"].concept_id
            example = rows["A worked example"].concept_id
            now += timedelta(days=1)
            lifecycle.run()
            self.assertEqual(surfaced("Let's debug"), {old})
            self.assertEqual(surfaced("I'm learning"), {example})
            self.assertEqual(surfaced("Just chatting"), set())

            correction = "When troubleshooting, give me a compact checklist instead."
            changed = remember("While troubleshooting, Robin prefers a compact checklist.",
                               source=correction, quote=correction)
            item = proposal(changed, "troubleshooting", "When troubleshooting", "Compact checklist")
            item.update(supersedes_id=old,
                        correction={"memory_id": changed.id, "quote": correction})
            replies[:] = [item]
            h.worker.run()
            new = h.store.applicability.get(old)["superseded_by"]
            self.assertEqual(surfaced("Let's debug"), set())
            self.assertEqual(surfaced("I'm learning"), {example})
            self.assertEqual(surfaced("Just chatting"), set())
            self.assertEqual(ConceptView(h.store).testable(
                min_unsettled=0.0, promote_min_confidence=1.0,
            ), [])

            now += timedelta(days=1)
            lifecycle.run()
            self.assertEqual(surfaced("Let's debug"), {new})
            self.assertEqual(surfaced("I'm learning"), {example})
            self.assertEqual(surfaced("Just chatting"), set())

            self.assertTrue(h.db.update_message_content(changed.source_message_id, "Never mind."))
            self.assertEqual(surfaced("Let's debug"), set())
            self.assertEqual(surfaced("I'm learning"), {example})

    def test_user_pass_creates_single_anchor_line(self) -> None:
        anchor = MemStub(
            500, "He asked me to explain code in depth with examples.",
            "self_tagged", 0.9,
        )
        h = WorkerHarness(
            _user_style_responder, clusters=[_user_cluster()],
            self_memories=[anchor],
        )
        stats = h.worker.run()
        self.assertTrue(stats["comm_style_dirty"])
        out = h.store.list_by(subject="user", kind="communication_style")
        self.assertEqual(len(out), 1)
        c = out[0]
        self.assertEqual(c.evidence_model, "set")
        self.assertEqual(c.distinct_source_count, 1)
        ev = h.store.evidence_of(c.concept_id)
        self.assertEqual(
            [(e.src_type, e.src_id) for e in ev], [("memory", "500")]
        )

    def test_aiko_pass_creates_first_person_line(self) -> None:
        anchor = MemStub(
            600, "I keep it short in casual chat with him.", "self", 0.9,
        )
        h = WorkerHarness(
            _aiko_style_responder, clusters=[], self_memories=[anchor],
        )
        stats = h.worker.run()
        self.assertTrue(stats["comm_style_dirty"])
        out = h.store.list_by(subject="aiko", kind="communication_style")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].subject, "aiko")

    def test_clean_rerun_is_noop(self) -> None:
        anchor = MemStub(500, "explain code in depth", "self_tagged", 0.9)
        h = WorkerHarness(
            _user_style_responder, clusters=[_user_cluster()],
            self_memories=[anchor],
        )
        h.worker.run()
        before = h.store.count()
        stats = h.worker.run()
        self.assertFalse(stats["comm_style_dirty"])
        self.assertEqual(h.store.count(), before)

    def test_disabled_switch_skips_pass(self) -> None:
        anchor = MemStub(500, "explain code in depth", "self_tagged", 0.9)
        agent = types.SimpleNamespace(
            concepts_enabled=True,
            concept_synthesis_enabled=True,
            communication_style_synthesis_enabled=False,
        )
        h = WorkerHarness(
            _user_style_responder, clusters=[_user_cluster()],
            self_memories=[anchor], agent=agent,
        )
        stats = h.worker.run()
        self.assertFalse(stats["comm_style_dirty"])
        self.assertEqual(
            h.store.list_by(subject="user", kind="communication_style"), []
        )

    def test_digest_shift_refires_settled_pass(self) -> None:
        # After a clean settled run, a material change in the style digest alone
        # (no new anchors/clusters) re-dirties the comm-style pass.
        anchor = MemStub(500, "explain code in depth", "self_tagged", 0.9)
        profile = _FakeProfileStore({})

        h = WorkerHarness(
            _user_style_responder, clusters=[_user_cluster()],
            self_memories=[anchor],
            user_profile_store=profile,
            user_id_provider=lambda: "u1",
        )
        h.worker.run()
        self.assertFalse(h.worker.run()["comm_style_dirty"])  # settled

        # Profile now names a style -> digest hash changes -> pass re-fires.
        profile.set("communication_style", "concise, prefers examples")
        self.assertTrue(h.worker.run()["comm_style_dirty"])


# ── style digest ─────────────────────────────────────────────────────────


class _FakeProfileStore:
    def __init__(self, fields):
        # fields: {name: value}
        self._fields = dict(fields)

    def set(self, name, value):
        self._fields[name] = value

    def fields(self, uid):
        return {
            k: types.SimpleNamespace(value=v, confidence=0.8)
            for k, v in self._fields.items()
        }


class _FakeStyleStore:
    def __init__(self, blob):
        self._blob = blob

    def load(self, uid):
        return self._blob


def _warmed_blob():
    # K13 labels on *deviation* from the user's own baseline, so the
    # digest needs both halves: a window sitting at one extreme and a
    # baseline sitting at the other, with enough recorded turns to clear
    # the baseline minimum.
    row = {
        "terseness": 0.95, "punctuation": 0.95, "playfulness": 0.95,
        "slang": 0.95, "question": 0.95, "word_count": 3,
    }
    return {
        "version": 2,
        "warmed": True,
        "baseline_turns": 200,
        "baselines": {
            axis: {"mean": 0.0, "var": 0.0}
            for axis in ("terseness", "punctuation", "playfulness", "slang", "question")
        },
        # >= style_signal_warmup_min (default 8) entries so current_signal() warms.
        "window": [dict(row) for _ in range(10)],
    }


class StyleDigestTests(unittest.TestCase):
    def _worker(self, **kw):
        return WorkerHarness(
            lambda s, u: {"concepts": []},
            clusters=[_user_cluster()],
            self_memories=[MemStub(1, "x", "self", 0.5)],
            **kw,
        ).worker

    def test_empty_without_uid(self) -> None:
        w = self._worker(
            user_profile_store=_FakeProfileStore(
                {"communication_style": "concise"}
            ),
            user_id_provider=None,  # no uid -> empty digest
        )
        self.assertEqual(w._build_style_digest("user"), "")

    def test_profile_only(self) -> None:
        w = self._worker(
            user_profile_store=_FakeProfileStore(
                {"communication_style": "concise, playful"}
            ),
            user_id_provider=lambda: "u1",
        )
        d = w._build_style_digest("user")
        self.assertIn("noted style: concise, playful", d)
        self.assertIn("user writes", d.lower())

    def test_style_labels_and_aiko_framing(self) -> None:
        w = self._worker(
            style_signal_store=_FakeStyleStore(_warmed_blob()),
            user_profile_store=_FakeProfileStore(
                {"communication_style": "concise"}
            ),
            user_id_provider=lambda: "u1",
        )
        user_digest = w._build_style_digest("user")
        self.assertIn("writes:", user_digest)  # K13 labels present
        self.assertIn("noted style: concise", user_digest)
        # aiko framing reads as "what he responds to", not "the user writes".
        aiko_digest = w._build_style_digest("aiko")
        self.assertIn("responds to", aiko_digest.lower())

    def test_empty_when_no_stores(self) -> None:
        w = self._worker(user_id_provider=lambda: "u1")
        self.assertEqual(w._build_style_digest("user"), "")


# ── proposer (direct): composition + digest + voice ──────────────────────


def _ctx(responder):
    calls: dict[str, str] = {}

    def call_llm(system, user):
        calls["system"] = system
        calls["user"] = user
        return responder(system, user)["concepts"]

    return ProposerContext(
        call_llm=call_llm, user_name="Jacob", assistant_name="Aiko"
    ), calls


def _clusters(*reps):
    return [(r, f"topic {r}", 10) for r in reps]


class ProposerTests(unittest.TestCase):
    def test_short_request_form_keeps_the_complete_user_message_and_checks_target(self):
        from app.core.concepts.concept_support import revision_hash
        from app.core.concepts.proposers.base import ExistingConcept
        from app.core.concepts.request_evidence import literal_request, request_item

        def note(mid, line, *, full=None):
            source = {"message_id": mid, "role": "user", "session_id": "u:home", "quote": line,
                      "revision": revision_hash(["user", full or line, "u:home"])}
            return types.SimpleNamespace(id=mid, kind="preference", content="Robin has a request.",
                                         metadata={"admission": {"subject": "user"},
                                                   "claim_fidelity": {"version": 1,
                                                   "basis": "reported", "sources": [source]}})

        prior = literal_request(note(1, "For packing, I prefer you to read the list."))
        line = "For packing, please show me the list instead."
        replacement = literal_request(note(2, line))
        other = literal_request(note(3, "For shopping, please read the list."))
        self.assertIsNone(literal_request(note(4, line, full=line + " Only on Fridays.")))
        self.assertIsNone(literal_request(note(5, "For packing, please read it unless I ask.")))
        self.assertIsNone(literal_request(note(6, "For packing, please read it when I ask.")))
        known = [ExistingConcept(10, "read the list", applicability=prior[1]),
                 ExistingConcept(11, "shopping list", applicability=other[1])]
        offered = {1: prior, 2: replacement}
        for item in ({"request_memory_id": 1}, {"request_memory_id": 2},
                     {"request_memory_id": 2, "supersedes_id": 11},
                     {"request_memory_id": 2, "supersedes_id": 99}):
            self.assertFalse(request_item(item, offered, known, "Robin"))
        result = request_item({"request_memory_id": 2, "supersedes_id": 10},
                              offered, known, "Robin")
        self.assertEqual(result["correction"], {"memory_id": 2, "quote": line})
        self.assertIn(line, result["label"])

    def test_single_anchor_accepted(self) -> None:
        def responder(system, user):
            return {"concepts": [{
                "label": "Go deep with examples about code",
                "evidence_memory_ids": [500],
                "confidence": 0.7,
            }]}

        ctx, _ = _ctx(responder)
        out = propose_communication_style_user(
            ctx, cluster_index=_clusters(100),
            memories=[MemStub(500, "explain in depth", "self_tagged", 0.9)],
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].kind, "communication_style")
        self.assertEqual(out[0].subject, "user")
        self.assertEqual(out[0].evidence, [("memory", "500")])

    def test_single_cluster_dropped(self) -> None:
        def responder(system, user):
            return {"concepts": [{
                "label": "a lone-cluster style",
                "evidence_cluster_reps": [100],
                "confidence": 0.9,
            }]}

        ctx, _ = _ctx(responder)
        out = propose_communication_style_user(
            ctx, cluster_index=_clusters(100, 101), memories=[],
        )
        self.assertEqual(out, [])

    def test_two_clusters_accepted(self) -> None:
        def responder(system, user):
            return {"concepts": [{
                "label": "Give the reasoning across these areas",
                "evidence_cluster_reps": [100, 101],
                "confidence": 0.7,
            }]}

        ctx, _ = _ctx(responder)
        out = propose_communication_style_user(
            ctx, cluster_index=_clusters(100, 101), memories=[],
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(
            out[0].evidence, [("cluster", "100"), ("cluster", "101")]
        )

    def test_reinforce_by_id(self) -> None:
        def responder(system, user):
            return {"concepts": [{
                "reinforces_id": 42,
                "evidence_memory_ids": [500],
                "rationale": "fresh support",
            }]}

        ctx, _ = _ctx(responder)
        out = propose_communication_style_user(
            ctx, cluster_index=_clusters(100),
            memories=[MemStub(500, "note", "self_tagged", 0.9)],
            existing=[ExistingConcept(id=42, label="Go deep about code")],
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].reinforces_id, 42)
        self.assertEqual(out[0].label, "")
        self.assertEqual(out[0].kind, "communication_style")

    def test_digest_is_guidance_in_prompt(self) -> None:
        ctx, calls = _ctx(lambda s, u: {"concepts": []})
        propose_communication_style_user(
            ctx, cluster_index=_clusters(100), memories=[],
            style_digest="How the user writes lately -- writes: terse",
        )
        self.assertIn("STYLE SIGNAL", calls["user"])
        self.assertIn("terse", calls["user"])
        self.assertIn("NOT evidence", calls["user"])

    def test_user_voice_third_person(self) -> None:
        ctx, calls = _ctx(lambda s, u: {"concepts": []})
        propose_communication_style_user(
            ctx, cluster_index=_clusters(100), memories=[]
        )
        self.assertIn("Jacob", calls["system"])
        self.assertNotIn("FIRST PERSON", calls["system"])

    def test_aiko_voice_first_person(self) -> None:
        ctx, calls = _ctx(lambda s, u: {"concepts": []})
        propose_communication_style_aiko(
            ctx, memories=[MemStub(600, "note", "self", 0.9)],
        )
        self.assertIn("FIRST PERSON", calls["system"])
        self.assertIn("Aiko", calls["system"])


# ── rendering header ─────────────────────────────────────────────────────


class RenderingTests(unittest.TestCase):
    def test_header_is_soft_delivery_framed(self) -> None:
        from app.core.session.inner_life_part1 import InnerLifePart1Mixin

        user = InnerLifePart1Mixin._concept_group_header(
            "user", "communication_style", "Jacob"
        )
        self.assertIn("Jacob", user)
        self.assertIn("conversation to feel", user)

        aiko = InnerLifePart1Mixin._concept_group_header(
            "aiko", "communication_style", "Jacob"
        )
        self.assertIn("chosen to show up", aiko)
        self.assertIn("Jacob", aiko)


class ApplicabilityTests(unittest.TestCase):
    def setUp(self):
        self.memory = types.SimpleNamespace(
            id=500, content="When troubleshooting, keep it brief except while learning.",
            kind="preference",
            created_at="2026-10-01T12:00:00+00:00",
        )
        self.payload = {
            "contexts": [{"name": "troubleshooting", "memory_id": 500,
                          "quote": "When troubleshooting"}],
            "exceptions": [{"name": "learning", "memory_id": 500,
                            "quote": "except while learning"}],
        }

    def test_contrastive_context_and_exception(self):
        from app.core.concepts.concept_applicability import (
            applicability_state, current_contexts, parse_applicability,
        )

        scope = parse_applicability(self.payload, {500: self.memory})
        self.assertIsNotNone(scope)
        self.assertEqual(scope["contexts"][0]["source_recorded_at"], self.memory.created_at)
        self.assertEqual(scope["contexts"][0]["observed_at"], "")
        self.assertEqual(applicability_state(scope, current_contexts("Let's debug")), "matched")
        self.assertEqual(applicability_state(scope, current_contexts("I'm learning")), "exception")
        self.assertEqual(applicability_state(scope, set()), "unknown_context")
        self.assertEqual(
            applicability_state(scope, {"learning", "troubleshooting"}), "unknown_context",
        )

    def test_invented_quote_or_source_is_not_admitted(self):
        from app.core.concepts.concept_applicability import parse_applicability

        self.assertIsNone(parse_applicability(self.payload, {}))
        self.memory.content = "A general delivery note without a context."
        self.assertIsNone(parse_applicability(self.payload, {500: self.memory}))

    def test_nonassertions_do_not_become_scoped_traits(self):
        from app.core.concepts.concept_applicability import parse_applicability

        original = self.memory.content
        for prefix in ('He quoted "', "Hypothetically, ", "In roleplay, ", "Supposing "):
            with self.subTest(prefix=prefix):
                self.memory.content = prefix + original
                self.assertIsNone(parse_applicability(self.payload, {500: self.memory}))
        self.memory.content = "He said '" + original + "'"
        self.assertIsNone(parse_applicability(self.payload, {500: self.memory}))

    def test_only_fresh_compatible_situation_supplies_context(self):
        from app.core.concepts.concept_applicability import current_contexts

        snapshot = types.SimpleNamespace(
            inferred=types.SimpleNamespace(status="active", shared_activity="learning Python"),
            inferred_stale=False, world_compatible=True,
        )
        self.assertEqual(current_contexts("Continue please", snapshot), {"learning"})
        self.assertEqual(current_contexts("Let's debug", snapshot), {"troubleshooting"})
        self.assertEqual(current_contexts('He quoted "learning Python"', snapshot), set())
        snapshot.inferred_stale = True
        self.assertEqual(current_contexts("Continue please", snapshot), set())

    def test_scoped_claims_survive_dedupe_merge_and_same_context_correction(self):
        from app.core.concepts.concept_applicability import parse_applicability
        from app.core.concepts.proposers.base import CandidateProposal

        h = WorkerHarness(lambda system, user: {"concepts": []}, self_memories=[self.memory])
        stats = {"added": 0, "reinforced": 0, "by_subject": {}}

        def proposal(label, name, quote, **kwargs):
            scope = parse_applicability(
                {"contexts": [{"name": name, "memory_id": 500, "quote": quote}]},
                {500: self.memory},
            )
            return CandidateProposal(
                label, "source-cited preference", 0.8, [("memory", "500")],
                "communication_style", "user", applicability=scope, **kwargs,
            )

        self.memory.content += " While learning, use detailed replies."
        brief = proposal("Keep replies brief", "troubleshooting", "When troubleshooting")
        detail = proposal("Use detailed replies", "learning", "While learning")
        h.worker._persist(brief, stats)
        first = h.store.list_by(kind="communication_style")[0]
        h.worker._persist(detail, stats)
        rows = h.store.list_by(kind="communication_style")
        self.assertEqual(len(rows), 2)
        second = next(row for row in rows if row.concept_id != first.concept_id)
        self.assertFalse(h.store.merge_into(
            canonical_id=first.concept_id, absorbed_id=second.concept_id,
        ))
        self.memory.content += " When troubleshooting, use detailed replies instead."
        changed = proposal(
            "Use detailed replies instead", "troubleshooting", "When troubleshooting",
            supersedes_id=first.concept_id,
        )
        changed.applicability["correction"] = {
            "memory_id": 500, "quote": "When troubleshooting, use detailed replies instead.",
        }
        h.worker._persist(changed, stats)
        self.assertEqual(h.store.count(), 3)
        self.assertIsNotNone(h.store.applicability.get(first.concept_id)["superseded_by"])
        self.assertNotIn("superseded_by", h.store.applicability.get(second.concept_id))
        self.assertEqual(h.store.get(first.concept_id).label, "Keep replies brief")
        self.assertEqual(h.store.get(second.concept_id).label, "Use detailed replies")
        changed.supersedes_id = second.concept_id
        h.worker._persist(changed, stats)
        self.assertEqual(h.store.count(), 3)
        self.assertNotIn("superseded_by", h.store.applicability.get(second.concept_id))

    def test_parser_admits_scope_only_from_cited_asserted_sources(self):
        def responder(system, user):
            return {"concepts": [{
                "label": "Brief while troubleshooting", "evidence_memory_ids": [500],
                "applicability": self.payload, "confidence": 0.8,
            }]}

        ctx, calls = _ctx(responder)
        result = propose_communication_style_user(ctx, memories=[self.memory])
        self.assertEqual(result[0].applicability["contexts"][0]["name"], "troubleshooting")
        self.assertIn("EXACT span", calls["system"])
        self.memory.content = "Hypothetical: " + self.memory.content
        self.assertEqual(propose_communication_style_user(ctx, memories=[self.memory]), [])

    def test_dates_are_cited_and_expiry_is_not_reinforcement_age(self):
        from unittest.mock import patch
        from app.core.concepts.concept_applicability import applicability_state, parse_applicability
        from app.core.infra import timephrase

        self.memory.content += " From 2026-10-01 until 2026-10-07."
        self.payload["validity"] = {
            "from": "2026-10-01", "until": "2026-10-07", "memory_id": 500,
            "quote": "From 2026-10-01 until 2026-10-07",
        }
        scope = parse_applicability(self.payload, {500: self.memory})
        with patch.object(timephrase, "now", return_value=timephrase.parse_iso("2026-10-08")):
            self.assertEqual(applicability_state(scope, {"troubleshooting"}), "outside_validity")
        self.payload["validity"]["until"] = "2099-01-01"
        self.assertIsNone(parse_applicability(self.payload, {500: self.memory}))

    def test_correction_quote_cannot_borrow_scope_from_another_note(self):
        def responder(system, user):
            return {"concepts": [{
                "label": "Use detail when troubleshooting", "evidence_memory_ids": [500],
                "applicability": self.payload, "supersedes_id": 42,
                "correction": {"memory_id": 500, "quote": "While learning, use detail instead."},
            }]}

        self.memory.content += " While learning, use detail instead."
        ctx, _ = _ctx(responder)
        self.assertEqual(propose_communication_style_user(
            ctx, memories=[self.memory],
            existing=[ExistingConcept(42, "Brief when troubleshooting")],
        ), [])

    def test_future_succession_keeps_current_claim_until_start_date(self):
        from unittest.mock import patch
        from app.core.concepts.concept_applicability import applicability_state
        from app.core.infra import timephrase

        h = WorkerHarness(lambda system, user: {"concepts": []})
        old = {"version": 1, "contexts": [{"name": "learning"}], "exceptions": []}
        new = {**old, "validity": {"from": "2026-11-01"}}
        h.store.applicability.record(1, old)
        h.store.applicability.record(2, new)
        h.store.applicability.supersede(1, 2, {"memory_id": 500, "quote": "explicit change"})
        with patch.object(timephrase, "now", return_value=timephrase.parse_iso("2026-10-08")):
            self.assertEqual(
                applicability_state(h.store.applicability.get(1), {"learning"}), "matched",
            )
            self.assertEqual(applicability_state(new, {"learning"}), "outside_validity")
        with patch.object(timephrase, "now", return_value=timephrase.parse_iso("2026-11-01")):
            self.assertEqual(
                applicability_state(h.store.applicability.get(1), {"learning"}), "superseded",
            )
            self.assertEqual(applicability_state(new, {"learning"}), "matched")

    def test_l55_context_corpus_and_corrupt_records(self):
        import json
        from pathlib import Path
        from app.core.concepts.concept_applicability import applicability_state, current_contexts

        corpus = json.loads((Path(__file__).parent / "fixtures" / "reasoning_l55.json").read_text())
        for case in corpus["applicability_cases"]:
            with self.subTest(case=case["id"]):
                self.assertEqual(current_contexts(case["turn"]), set(case["contexts"]))
        for scope in (None, {}, {"version": 1, "contexts": None},
                      {"version": 1, "contexts": [{"name": "unknown"}]},
                      {"version": 1, "contexts": [{"name": "learning"}], "validity": None}):
            with self.subTest(scope=scope):
                self.assertEqual(applicability_state(scope, {"learning"}), "unknown")

    def test_exception_span_cannot_be_recast_as_positive_context(self):
        from app.core.concepts.concept_applicability import parse_applicability

        payload = {"contexts": [{"name": "learning", "memory_id": 500,
                                 "quote": "while learning"}]}
        self.assertIsNone(parse_applicability(payload, {500: self.memory}))

    def test_everyday_casual_phrases_are_source_cited_contexts(self):
        from app.core.concepts.concept_applicability import (
            applicability_state, current_contexts, parse_applicability,
        )

        for phrase in (
            "just chatting", "just talking", "catching up", "hanging out",
            "everyday discussion", "relaxed conversation", "light-hearted chat", "chitchat",
        ):
            with self.subTest(phrase=phrase):
                memory = types.SimpleNamespace(id=501, content=f"When {phrase}, keep it warm.")
                scope = parse_applicability(
                    {"contexts": [{"name": "casual", "memory_id": 501,
                                   "quote": f"When {phrase}"}]}, {501: memory},
                )
                self.assertIsNotNone(scope)
                self.assertEqual(current_contexts(f"Let's spend time {phrase}"), {"casual"})
                self.assertEqual(applicability_state(scope, {"casual"}), "matched")

    def test_casual_extension_does_not_guess_from_generic_chat_or_override_ambiguity(self):
        from app.core.concepts.concept_applicability import current_contexts

        for text in ("Explain the chat server", "Let's discuss the film", "Hello!",
                     "Hypothetically, just chatting", 'He quoted "hanging out"',
                     "Stop just chatting"):
            with self.subTest(text=text):
                self.assertEqual(current_contexts(text), set())
        self.assertEqual(
            current_contexts("I'm learning while just chatting"), {"learning", "casual"},
        )
        snapshot = types.SimpleNamespace(
            inferred=types.SimpleNamespace(status="active", shared_activity="hanging out"),
            inferred_stale=False, world_compatible=True,
        )
        self.assertEqual(current_contexts("Continue please", snapshot), {"casual"})
        self.assertEqual(current_contexts("Let's debug", snapshot), {"troubleshooting"})
        self.assertEqual(current_contexts("No longer hanging out", snapshot), set())


if __name__ == "__main__":
    unittest.main()
