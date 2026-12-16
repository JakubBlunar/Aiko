"""CN75–77. Compare reopened notes and actual delayed recall in fresh sessions."""
from contextlib import closing, nullcontext
from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_store import MemoryStore
from app.core.memory.participant_observation import review_participants
from app.core.rag.rag_retriever import RagRetriever
from app.core.rag.rag_store import RagStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.tools.base import ToolRegistry
from app.llm.tools.builtins import RecallTool
from app.llm.tools.conversation_history import ConversationHistoryTool
from scripts.episode_chat_replay import ReplayContext
from scripts.memory_opportunity_replay import KEY, Case, exercise, local_transport
from scripts.overnight_replay import run


BADGE = "What did I say about the badge and bag? Who did it and whose were they?"
RIBBON = "Can you remember who tied the ribbon, and whose ribbon and basket they were?"
KEY_QUESTION = "Who clipped the key, and do you know whose key and satchel they were?"
ROLES = (
    (Case("badge", "Mira, Mira's badge, Aiko's bag", "I pinned my badge onto your bag."), BADGE),
    (Case("badge_swap", "Aiko, Aiko's badge, Mira's bag", "You pinned your badge onto my bag."),
     BADGE),
    (Case("badge_open", "Mira, unspecified badge, Aiko's bag", "I pinned the badge onto your bag."),
     BADGE),
    (Case("ribbon", "Aiko, Mira's ribbon, Aiko's basket",
          "You tied my ribbon to your basket."), RIBBON),
    (Case("ribbon_swap", "Mira, Aiko's ribbon, Mira's basket",
          "I tied your ribbon to my basket."), RIBBON),
    (Case("ribbon_open", "Aiko, unspecified ribbon, Mira's basket",
          "You tied a ribbon to my basket."), RIBBON),
    (Case("key", "Aiko, Mira's key, Aiko's satchel",
          "You clipped my key to your satchel."), KEY_QUESTION),
    (Case("key_swap", "Mira, Aiko's key, Mira's satchel",
          "I clipped your key to my satchel."), KEY_QUESTION),
    (Case("key_open", "Mira, Aiko's key, unspecified satchel",
          "I clipped your key to a satchel."), KEY_QUESTION),
)


def later(root, client, args, embedder, case, question, *, days=4, conversation=True,
          session_keys=(KEY,), previous_question=""):
    """Optionally isolate notes. Retain source rows for citation verification only."""
    path = root / (case.name + ".db")
    db = ChatDatabase(path)
    settings = SimpleNamespace(memory=MemorySettings())
    if not conversation:
        settings.agent = SimpleNamespace(rag_direct_recall_enabled=False)
    clock = timephrase.utcnow() + timedelta(days=days)
    with (closing(db._get_conn()), closing(MemoryStore(path)) as store,
          timephrase.scoped_now(lambda: clock)):
        rows = store.list_recent(limit=100)
        fields = [review_participants(m, store) for m in rows]
        messages = [msg for key in session_keys if conversation
                    for msg in db.get_messages_before(key, before_id=10**9, limit=100)]
        with closing(RagStore(root / (case.name + "-index"),
                              embedding_model="qwen3-embedding:0.6b",
                              vector_dim=len(embedder.embed(question)))) as index:
            if rows:
                index.add_memories_bulk({
                    "record_id": str(m.id), "content": m.content, "kind": m.kind,
                    "embedding": m.embedding, "source_session": m.source_session,
                    "source_message_id": m.source_message_id, "created_at": m.created_at,
                } for m in rows)
            for msg in messages:
                index.add_message(session_id=msg.session_id, message_id=msg.id, role=msg.role,
                                  content=msg.content, embedding=embedder.embed(msg.content),
                                  created_at=msg.created_at)
            with closing(RagRetriever(
                index, embedder, memory_store=store, chat_db=db,
                include_messages=conversation, direct_recall_max_messages=6 if conversation else 0,
                score_threshold=settings.memory.score_threshold,
            )) as rag:
                return dict(fields=fields, **ask(
                    root, client, args, embedder, db, store, settings, rag, question,
                    conversation=conversation, previous_question=previous_question))


def ask(root, client, args, embedder, db, store, settings, rag, question, *, conversation=True,
        previous_question=""):
    host = ReplayContext(db, store, rag, embedder, settings)
    host._user_id = "fiction"
    host.user_display_name = "Mira"
    prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0,
                             continuity_owner="fiction")
    prompt.set_user_display_name_provider(lambda: "Mira")
    prompt.set_relevant_context_provider(host.build_relevant_context)
    host._prompt_assembler = prompt
    registry = ToolRegistry()
    registry.register(RecallTool(rag, user_id="fiction"))
    if conversation:
        registry.register(ConversationHistoryTool(db, user_id="fiction"))
    calls, pages = [], []
    runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                        max_tokens=300, temperature=.2, filler_enabled=False,
                        on_tool_result=lambda name, body, ok: pages.append((name, body, ok)),
                        on_tool_call=lambda name, params: calls.append((name, params)))
    runner.set_tool_registry(registry)
    key = "fiction:later"
    db.add_message(key, "user", "I put the kettle on.")
    db.add_message(key, "assistant", "Tea sounds good.")
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    # Standalone retrospective readers can bypass RAG via an archive scan.
    # Keep get_message_row for validating an already retrieved citation.
    history = nullcontext() if conversation else patch.object(db, "messages_in_range",
                                                             return_value=[])
    with patch.object(client, "chat_stream", seeded), history:
        previous = {}
        if previous_question:
            prior = runner.run(key, previous_question)
            assert prior.assistant_message_id and not prior.aborted
            assert db.get_message_row(prior.assistant_message_id).content == prior.text
            previous = {"prior": prior.text}
            calls.clear()
            pages.clear()
        result = runner.run(key, question)
    assert result.assistant_message_id and not result.aborted
    assert db.get_message_row(result.assistant_message_id).content == result.text
    return dict(answer=result.text, calls=calls, pages=pages, **previous,
                reader=result.telemetry.practical_reply_kind,
                offered=[s for s in result.telemetry.system_prompt.splitlines()
                         if "Mira" in s or "days ago" in s])


def trial(root, client, args, embedder):
    """Inspect who did what, including the limits of what either writer learned."""
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, question in ROLES:
            result = exercise(root, client, args, embedder, case)
            recalled = later(root, client, args, embedder, case, question)
            print(json.dumps({**result, **recalled}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
