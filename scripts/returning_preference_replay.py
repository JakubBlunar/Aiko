"""CN12. A real merge, closed database and normal self-history tool on fictional events."""
from contextlib import closing
from datetime import timedelta
import json
from unittest.mock import patch

import numpy as np

from app.core.concepts.concept_drift import _because_for
from app.core.concepts.concept_learning_event_store import (
    ConceptAlias, ConceptLearningEventStore, LearningEvent,
)
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.session.understanding_reads_mixin import UnderstandingReadsMixin
from app.llm.tools.base import ToolRegistry
from app.llm.tools.builtins import RecallSelfHistoryTool
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


CASES = (
    ("move", "morning walks", "You moved across town", ""),
    ("why", "morning walks", "You moved across town",
     "I stopped enjoying morning walks because my new street was noisy."),
    ("music", "choir practice", "The conductor changed", ""),
    ("room", "choir practice", "The conductor changed",
     "I lost interest in choir practice because the new room echoed."),
    ("outdoors", "outdoor painting", "The park opened", ""),
    ("cold", "outdoor painting", "The park opened",
     "I lost interest in outdoor painting because my fingers got cold."),
)


def seed(path, db, case, merge):
    name, activity, _, reason = case
    now = timephrase.utcnow()

    def stamp(days):
        return (now - timedelta(days=days)).isoformat()

    store = ConceptStore(db)
    events = ConceptLearningEventStore(db)
    store.set_alias_sink(lambda data: events.record_alias(ConceptAlias(**data)))
    label = "I enjoy " + activity
    current = store.add(Concept(label=label, kind="taste", subject="aiko", status="active",
                                first_evidence_at=stamp(15), confidence=.8))
    old = current
    if merge:
        old = store.add(Concept(label="I like " + activity, kind="taste", subject="aiko",
                                status="active", first_evidence_at=stamp(18), confidence=.7))
    for day, kind, cid, text in [
        (15, "emergence", old, "I enjoyed " + activity + "."),
        (9, "loss", old, reason or "I lost interest in " + activity + "."),
        (3, "revival", current, "I enjoy " + activity + " again."),
    ]:
        session = "fiction:earlier"
        with timephrase.scoped_now(lambda day=day: timephrase.parse_iso(stamp(day))):
            mid = db.add_message(session, "assistant", text)
            with closing(MemoryStore(path)) as memories:
                memory = memories.add(
                    text, "self", np.eye(16)[day], source_session=session, source_message_id=mid,
                    metadata={"admission": {"subject": "assistant", "writer": "extractor",
                              "evidence": [{"message_id": mid, "quote": text}]}},
                )
                assert memory
        store.add_edge(ConceptEdge("memory", str(memory.id), "concept", str(cid), "evidence"))
        assert events.add(LearningEvent(
            shape=kind, concept_id=cid, kind="taste", subject="aiko", new_label=label,
            because=_because_for(kind, label, label), evidence_labels=(text,),
            evidence_refs=(("memory", str(memory.id)),),
            fingerprint=name + kind, created_at=stamp(day), salience=.8))
    if merge:
        assert store.merge_into(canonical_id=current, absorbed_id=old)
        assert events.resolve_alias(old) == current
    return current, old


def ask(root, db, memories, client, args, case, merge):
    host = UnderstandingReadsMixin()
    host._concept_store = ConceptStore(db)
    host._concept_store.load_all()
    host._concept_learning_store = ConceptLearningEventStore(db)
    host._user_id = "fiction"
    host._memory_store = memories
    host._chat_db = db
    registry = ToolRegistry()
    registry.register(RecallSelfHistoryTool(None, host.understanding_history))
    calls, pages = [], []
    prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0)
    prompt.set_user_display_name_provider(lambda: "Mira")
    runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                        max_tokens=300, temperature=.2, filler_enabled=False,
                        on_tool_result=lambda name, body, ok: pages.append((name, body, ok)),
                        on_tool_call=lambda name, params: calls.append((name, params)))
    runner.set_tool_registry(registry)
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    name, activity, nearby, reason = case
    question = ("Can you check your history for how you felt about " + activity +
                " over time? " + nearby +
                " around then. Do you remember why your interest faded?")
    with patch.object(client, "chat_stream", seeded):
        result = runner.run("fiction:later", question)
    assert not result.aborted and result.assistant_message_id
    assert db.get_message_row(result.assistant_message_id).content == result.text
    return dict(case=name, merge=merge, seed=args.seed, expected=reason,
                record=host.understanding_history(query=activity),
                calls=calls, pages=pages, answer=result.text)


def trial(root, client, args, embeddings):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case in CASES:
            for merge in (False, True):
                path = root / (case[0] + str(merge) + ".db")
                db = ChatDatabase(path)
                with closing(db._get_conn()):
                    seed(path, db, case, merge)
                db = ChatDatabase(path)
                with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
                    result = ask(root, db, memories, client, args, case, merge)
                    print(json.dumps(result), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
