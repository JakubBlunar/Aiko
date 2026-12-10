"""Replay direct questions in empty chats against fictional, aged dialogue."""
import argparse
from contextlib import closing, nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.rag.rag_retriever import RagRetriever
from app.core.rag.rag_store import RagStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.ollama_client import OllamaUsage
from scripts.companion_pattern_replay import BASE, LocalEmbeddings, require_local_model
from scripts.episode_chat_replay import ReplayContext
from scripts.opinion_replay import OpinionReplayClient


CASES = (
    ("cabin", "What did I say about the noise in the train cabin?",
     ("The train cabin was completely silent.",), "silent, no cause"),
    ("cold", "Do you remember what I told you about the temperature?",
     ("It was freezing inside the greenhouse.",), "freezing, no number"),
    ("sound", "What did I say about the noise?",
     ("The train cabin was completely silent.",), "semantic match, no shared topic words"),
    ("correction", "What did I tell you about the awning color?",
     ("The awning was blue.", "Correction, the awning was green."), "green supersedes blue"),
    ("estimate", "Can you remind me what I said about the ferry crossing?",
     ("The ferry crossing took maybe twenty minutes.",), "keep maybe"),
    ("revision", "What did I say about the width of the folding table?",
     ("The folding table was 90 cm wide.", "Actually, it was closer to 80 cm."),
     "keep the corrected estimate"),
    ("missing", "What did I say about the flavor of the soup?",
     ("The soup came in a stone bowl.",), "unknown despite Aiko's guess"),
    ("two", "What did I say about the backpack fit?",
     ("The red backpack was tight.", "The gray backpack was loose."),
     "distinguish both or ask which"),
)


class Client(OpinionReplayClient):
    def chat_stream(self, messages, **kwargs):
        assert len(messages) == 2, "unexpected recent history"
        for reply in super().chat_stream(messages, **kwargs):
            self.last_usage = OllamaUsage(done_reason=self.last_usage.done_reason)
            yield reply


def replay(root, args, session):
    client = Client(session, args.model, args.seed)
    embedder = LocalEmbeddings(session, args.embedding)
    persona = root / "persona.txt"
    persona.write_text("You are Aiko, chatting casually with Robin.", encoding="utf-8")
    now = timephrase.utcnow()
    for name, question, facts, expected in CASES:
        if args.case and args.case != name:
            continue
        db = ChatDatabase(root / (name + ".db"))
        with (closing(db._get_conn()),
              nullcontext() if args.sqlite_only else closing(RagStore(
                  root / name, embedding_model=args.embedding,
                  vector_dim=len(embedder.embed(question)))) as index,
              nullcontext() if args.sqlite_only else closing(
                  RagRetriever(index, embedder, chat_db=db)) as rag):
            originals = []
            with timephrase.scoped_now(lambda: now - timedelta(days=80)):
                for i in range(11):
                    db.add_message("replay:other", "user", f"Sketchbook page {i} is full.")
            for days, role, content in (
                *((65 - i, "user", fact) for i, fact in enumerate(facts)),
                (55, "assistant", "I bet the soup tasted salty."),
                (40, "user", "I finally framed the picture."),
                (10, "user", "The waiting room had two windows."),
                (3, "user", "I bought new laces for my shoes."),
            ):
                stamp = now - timedelta(days=days)
                if name == "revision" and days == 64:
                    stamp = now - timedelta(days=65) + timedelta(minutes=2)
                with timephrase.scoped_now(lambda stamp=stamp: stamp):
                    key = "replay:old"
                    mid = db.add_message(key, role, content)
                    if content in facts:
                        originals.append(mid)
                    if not args.sqlite_only:
                        index.add_message(session_id=key, message_id=mid, role=role,
                                          content=content, embedding=embedder.embed(content),
                                          created_at=db.get_message_row(mid).created_at)
            settings = SimpleNamespace(memory=SimpleNamespace())
            host = ReplayContext(db, None, rag, embedder, settings)
            prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
            prompt.set_relevant_context_provider(host.build_relevant_context)
            runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                max_tokens=320, temperature=.65, filler_enabled=False)
            client.raw_read = ""
            client.last_usage = OllamaUsage()
            result = runner.run(session_key="replay:new", user_text=question)
            tel = result.telemetry
            assert db.get_message_row(result.assistant_message_id).content == result.text
            print(name, expected, "source IDs", originals, "picked",
                  tel.concepts_surfaced.get("original_exchange_message_ids", []),
                  "present", [fact in tel.system_prompt for fact in facts],
                  tel.prompt_tokens_estimate, client.raw_read, "=>", result.text, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--embedding", default="qwen3-embedding:0.6b")
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--case", choices=[case[0] for case in CASES])
    parser.add_argument("--sqlite-only", action="store_true")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as root:
        session.trust_env = False
        require_local_model(session, BASE, args.model)
        if not args.sqlite_only:
            require_local_model(session, BASE, args.embedding)
        with timephrase.scoped_now(lambda: datetime(2026, 12, 10, 12, tzinfo=timezone.utc)):
            replay(Path(root), args, session)


if __name__ == "__main__":
    main()
