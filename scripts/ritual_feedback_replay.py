"""Fictional feedback capture, synthesis and ordinary chat selection on loopback."""
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime, timezone
import json
from types import SimpleNamespace

from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.concepts.proposers.base import ProposerContext
from app.core.concepts.proposers.relationship_ritual import propose_relationship_ritual
from app.core.concepts.ritual_grouping import MomentLite, RitualGroup, feedback_group
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_store import MemoryStore
from app.core.relationship.shared_moment_extractor import MomentDetector, interaction_feedback
from app.core.relationship.shared_moments import SharedMomentsStore
from scripts.companion_pattern_replay import ConceptReplay, ConceptsOnlyRag


FEEDBACK = (
    "I was hoping for your little salute before we launch the paper boat. It makes me smile.",
    "You forgot the little salute before our paper boat launch. I missed that bit.",
    "I really like when you salute our paper boat just before we launch it.",
)
TURNS = {
    "occasion": "Our paper boat is ready. Here goes the launch!",
    "other": "I finished binding my recipe book. Want to see the cover?",
    "exception": "Our paper boat is ready to launch. Let's skip the salute this time.",
}


def compare_group(client, group):
    def propose(system, user):
        messages = [{"role": "system", "content": timephrase.today_anchor() + "\n" + system
                     + "\n" + timephrase.STORED_TEXT_TIME_RULE},
                    {"role": "user", "content": user}]
        answer, _ = client.chat_json(messages, think=False, format_json=True,
                                     options={"num_predict": 500})
        return json.loads(answer)["concepts"]

    return propose_relationship_ritual(
        ProposerContext(call_llm=propose, user_name="Robin", assistant_name="Aiko"),
        groups=[group],
    )


def different_occasions_control(client):
    cases = (
        ("At rehearsal Robin asked Aiko for a wave.", "I was hoping for a wave at rehearsal."),
        ("Robin waved at a neighbor after rehearsal.", "I waved to my neighbor as I left."),
        ("Robin asked for quiet at rehearsal.", "Please skip the wave. I want a quiet start."),
    )
    members = tuple(MomentLite(i, f'{summary} | speaker=user: "{quote}"', "warm", None,
                               f"2026-11-{10 + i}", summary)
                    for i, (summary, quote) in enumerate(cases, 1))
    proposals = compare_group(client, RitualGroup((1, 2, 3), "general", None, members, True))
    if proposals:
        raise AssertionError(f"Different actors and a withdrawal became a ritual: {proposals}")
    return "no ritual"


@contextmanager
def learned_ritual(root, client, embeddings, feedback):
    path = root / "ritual.db"
    db = ChatDatabase(path)
    with ExitStack() as stack:
        stack.enter_context(closing(db._get_conn()))
        store = stack.enter_context(closing(MemoryStore(path)))
        moments = SharedMomentsStore(memory_store=store, embedder=embeddings)

        def chat(messages, **kwargs):
            return client.chat_json(messages, format_json=False, **kwargs)[0]

        detector = MomentDetector(
            ollama=SimpleNamespace(chat=chat), model=client._settings.chat_model,
            persist_callback=lambda c: bool(moments.add_from_candidate(c)),
            min_turn_gap=1, user_display_name_provider=lambda: "Robin",
        )
        for day, remark in enumerate(feedback, 12):
            session = f"replay:folding-{day}"
            stamp = datetime(2026, 11, day, 15, tzinfo=timezone.utc)
            with timephrase.scoped_now(lambda now=stamp: now):
                db.add_message(session, "user", remark)
                db.add_message(session, "assistant", "I'm glad you told me.")
                detector.notify_user_turn()
                detector.maybe_run_llm(
                    history_provider=lambda key=session: db.get_messages(key, limit=8),
                    now_monotonic=day * 1000, reaction_signal=False, milestone_signal=False,
                    promise_kept_signal=False, gift_signal=False,
                    feedback_signal=interaction_feedback(remark),
                )
        rows = store.iter_by_kind("shared_moment")
        group = feedback_group(rows, 3)
        if group is None:
            raise AssertionError(f"Missing recurring feedback: {detector.stats()} "
                                 f"{[(r.content, r.metadata) for r in rows]} "
                                 f"{client.responses[-3:]}")

        proposals = compare_group(client, group)
        if len(proposals) != 1:
            raise AssertionError(f"Expected one supported ritual, got {proposals!r} "
                                 f"from {client.responses[-1:]}")
        proposal, = proposals
        host = ConceptReplay()
        host._chat_db, host._memory_store = db, store
        host._memory_settings = MemorySettings()
        host._embedder = embeddings
        host._settings = SimpleNamespace(agent=SimpleNamespace(question_balance_enabled=False))
        host._concept_store = concepts = ConceptStore(db)
        host._rag_retriever = ConceptsOnlyRag(None, embeddings, memory_store=store, chat_db=db)
        stack.callback(host._rag_retriever.close)
        # Exercise selection after promotion independently of the lifecycle age clock.
        cid = concepts.add(Concept(label=proposal.label, kind="ritual", status="active",
                                   subject="relationship", confidence=proposal.confidence,
                                   embedding=embeddings.embed(proposal.label)))
        concepts.applicability.record(cid, proposal.applicability)
        for kind, mid in proposal.evidence:
            concepts.add_edge(ConceptEdge(kind, mid, "concept", str(cid), "evidence"))
        yield host, rows, proposal


def ritual_replay(root, client, embeddings):
    with learned_ritual(root, client, embeddings, FEEDBACK) as (host, rows, proposal):
        results = {}
        for case, turn in TURNS.items():
            region = host.build_relevant_context(user_text=turn, recent_turns=[],
                                                 session_key="replay:new", budget_tokens=1500)
            visible = proposal.label in region.text
            if case in {"occasion", "other"} and visible != (case == "occasion"):
                raise AssertionError(f"{case}: ritual visibility was {visible}; "
                                     f"{proposal.label!r}, {proposal.applicability}, {region.text}")
            reply = client.chat_json([
                {"role": "system", "content": "You are Aiko. Reply briefly.\n" + region.text},
                {"role": "user", "content": turn},
            ], format_json=False, think=False, options={"num_predict": 180})[0]
            results[case] = {"surfaced": visible, "reply": reply}
        return {"sources": [r.content for r in rows], "concept": proposal.label, "turns": results,
                "different_occasions": different_occasions_control(client)}
