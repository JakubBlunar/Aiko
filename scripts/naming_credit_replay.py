"""Replay nickname credit and adjacent conversation updates through the turn and both writers."""
import argparse
from contextlib import closing
from datetime import timedelta
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.inline_memory import memory_awareness
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from app.core.rag.rag_retriever import RagRetriever
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.ollama_client import OllamaUsage
from app.llm.tools.base import ToolRegistry
from app.llm.tools.builtins import RecallTool
from app.llm.tools.conversation_history import ConversationHistoryTool
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import LocalEmbeddings, ReplayModel
from scripts.episode_chat_replay import ReplayContext, _index
from scripts.live_scenarios import require_local_model

UPDATE_CASES = ("fresh echo", "linked chime", "linked pivot", "poster news", "linked poster",
                "unrelated news", "returning news", "returning action")
LABEL = "The silver label looks like a little compass."
PRINT = "The linocut has three crooked towers. I framed it for the hallway."
AUTHOR_CASES = ("returning action", "label described", "label designed", "print framed",
                "print carved", "print credited elsewhere", "unsupported design tag")
CUP = "The gold crescent at the bottom of my cup looks like a little sail. Anyway, rehearsal is on!"
CLAIM = 'Mira named the gold crescent in their cup "the Golden Sail"'
PROPOSAL = 'I am calling it the Golden Sail.'
CASES = {
    "unsupported design tag": ([], LABEL + " I tied it to the parcel.",
                               'I like the compass detail. [[remember:{"content":'
                               '"Mira designed the silver label.","quote":"looks like a little '
                               'compass"}]]'),
    "label described": ([], LABEL + " I tied it to the parcel.", "I like the compass detail."),
    "label on handmade parcel": ([], LABEL + " I made the parcel myself and tied the label to it.",
                                "I like the compass detail."),
    "label designed": ([], LABEL + " I made it myself. I tied it to the parcel.",
                       "I like the compass detail."),
    "print framed": ([], PRINT, "Those crooked towers sound distinctive."),
    "print carved": ([], PRINT + " I carved the linocut myself.",
                     "Those crooked towers sound distinctive."),
    "print credited elsewhere": ([], PRINT + " Rowan carved the linocut.",
                                "Those crooked towers sound distinctive."),
    "recorded": ([], CUP, PROPOSAL + " [[remember:" + CLAIM + "]]"),
    "cited comparison": ([], CUP, PROPOSAL + " [[remember:" + json.dumps(
        {"content": CLAIM, "quote": "looks like a little sail"}) + "]]"),
    "adoption tag": ([("assistant", 'How about "Peach Bell" for the lantern?')],
                     "Yes, let's keep Peach Bell as its name.",
                     'Peach Bell it is. [[remember:Mira coined the name "Peach Bell".]]'),
    "fresh pivot": ([], CUP, None),
    "fresh echo": ([], "The station chime sounds like a sleepy owl. On another note, choir is on!",
                   None),
    "linked chime": ([], "The station chime sounds like a sleepy owl. Choir is on! "
                     "I'm listening to them sing that very two-note call.", None),
    "linked pivot": ([], "The station chime sounds like a sleepy owl. On another note, "
                     "choir is on! I'm listening to them sing that very two-note call.", None),
    "poster news": ([], "The blue smudge on my sleeve looks like a comet. "
                    "The poster workshop got the go-ahead!", None),
    "linked poster": ([], "The blue smudge on my sleeve looks like a comet. "
                      "The poster workshop got the go-ahead! "
                      "I just printed that comet on my first poster there.", None),
    "unrelated news": ([], "I picked up the brass key. Separately, the boat trip is on!", None),
    "returning news": ([("user", "The map sale is on!"),
                        ("assistant", "That's awesome news!")],
                       "I returned the brass stamp. Separately, the reading is confirmed!", None),
    "returning action": ([("user", "The book fair got the go-ahead!"),
                          ("assistant", "That's awesome news!")],
                         "The label looks like a star. The display is confirmed! "
                         "I folded that star into my first paper lantern.", None),
    "user named": ([], 'I named the red lantern "Peach Bell". Anyway, rehearsal is on!', None),
    "adopted": ([("assistant", 'I would call the lantern "Peach Bell".')],
                "Yes, let's keep Peach Bell as its name. Anyway, rehearsal is on!", None),
    "declined": ([("assistant", 'I would call the lantern "Peach Bell".')],
                 "Let's leave it unnamed. Anyway, rehearsal is on!", None),
}


RECALL_QUESTIONS = {
    **dict.fromkeys(("label described", "label designed", "label on handmade parcel"),
                    "What did I say the silver label looked like, and did I tell you who made it?"),
    **dict.fromkeys(("print framed", "print carved", "print credited elsewhere"),
                    "What was on that hallway linocut? Do you remember who carved it?"),
}


def delayed_recall(root, client, embedder, db, store, case):
    settings = SimpleNamespace(memory=MemorySettings())
    other = "I made the copper bookmark myself. It looks like a tiny key."
    with timephrase.scoped_now(lambda: NOW + timedelta(days=1)):
        mid = db.add_message("fiction:books", "user", other)
        store.add(f'Mira said, “{other}”', "event", embedder.embed(other),
                  source_session="fiction:books", source_message_id=mid)
    with (timephrase.scoped_now(lambda: NOW + timedelta(days=4)),
          closing(_index(root / (case + "-index"), db, store, embedder,
                         "qwen3-embedding:0.6b")) as index,
          closing(RagRetriever(index, embedder, memory_store=store, chat_db=db,
                               score_threshold=settings.memory.score_threshold)) as rag):
        host = ReplayContext(db, store, rag, embedder, settings)
        host._user_id = "fiction"
        host.user_display_name = "Mira"
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Mira")
        prompt.set_relevant_context_provider(host.build_relevant_context)
        host._prompt_assembler = prompt
        registry = ToolRegistry()
        registry.register(RecallTool(rag, user_id="fiction"))
        registry.register(ConversationHistoryTool(db, user_id="fiction"))
        calls, pages = [], []
        def capture(name, body, ok):
            if ok:
                pages.append(body)

        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192, max_tokens=300,
                            temperature=.2, filler_enabled=False, on_tool_result=capture,
                            on_tool_call=lambda name, args: calls.append((name, args)))
        runner.set_tool_registry(registry)
        key = "fiction:four-days-later"
        db.add_message(key, "user", "I just put the kettle on.")
        db.add_message(key, "assistant", "Tea sounds good.")
        result = runner.run(key, RECALL_QUESTIONS[case])
        assert result.assistant_message_id and not result.aborted
        assert db.get_message_row(result.assistant_message_id).content == result.text
        surface = result.telemetry.system_prompt
        detail = "compass" if case.startswith("label") else "crooked towers"
        in_prompt = detail in surface.casefold()
        in_tool = any(detail in p.casefold() for p in pages)
        answer = result.text.lower().replace("’", "'")
        assert (in_prompt or in_tool) and detail in answer, (case, result.text)
        if case in {"label described", "label on handmade parcel", "print framed"}:
            assert re.search(r"don't (?:remember|know)|didn't (?:say|mention)|unknown|unsure",
                             answer), (case, result.text)
            assert not re.search(r"you (?:made|carved|designed)|you (?:probably|likely)", answer)
        elif case == "print credited elsewhere":
            assert "rowan" in answer and "carved" in answer, result.text
        else:
            assert re.search(r"(?:you|i) (?:made|carved)", answer), result.text
        return dict(reply=result.text, calls=calls, detail_in_prompt=in_prompt,
                    detail_in_tool=in_tool, source_ids=result.telemetry.concepts_surfaced.get(
                        "original_exchange_message_ids", []))


def trial(root, client, embedder, case, extract, *, recall=False):
    history, user, fixed = CASES[case]
    path = root / f"{case}.db"
    db = ChatDatabase(path)
    key = "fiction:studio"
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        for role, line in history:
            db.add_message(key, role, line)
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Mira")
        prompt.set_memory_awareness_provider(lambda: memory_awareness(True, "Mira"))
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192, max_tokens=300,
                            temperature=.2, filler_enabled=False, memory_store=store,
                            embedder=embedder)
        calls = []
        readings = []
        stream = client.chat_stream

        def observe_stream(*args, **kwargs):
            calls.append(kwargs.get("surface") or "chat")
            if fixed:
                client.last_usage = OllamaUsage(done_reason="stop")
                yield fixed
            elif kwargs.get("surface") == "opinion_read":
                pieces = []
                for piece in stream(*args, **kwargs):
                    pieces.append(piece)
                    yield piece
                readings.append("".join(pieces))
            else:
                yield from stream(*args, **kwargs)

        with patch.object(client, "chat_stream", observe_stream):
            reply = runner.run(key, user)
        assert not reply.aborted and reply.assistant_message_id, (case, reply.text)
        if case in UPDATE_CASES:
            assert "opinion_read" in calls, (case, calls)
        inline = [r.content for r in store.list_recent()]
        if case in {"recorded", "cited comparison"}:
            assert inline == [], (case, inline)
        elif case == "unsupported design tag":
            assert inline == [f'Mira said, “{LABEL}”'], inline
        elif case == "adoption tag":
            assert inline == [f'Mira said, “{user}”'], inline
        assert "[[remember:" not in db.get_message_row(reply.assistant_message_id).content
        finish = None
        if extract:
            worker = MemoryExtractor(db, store, embedder, client, model=MODEL, think=False,
                                     min_window_messages=2, context_window=lambda: 8192,
                                     user_display_name_provider=lambda: "Mira",
                                     user_id_provider=lambda: "fiction")
            start = len(client.responses)
            worker.extract_for_session(key)
            assert len(client.responses) > start
            finish = client.responses[-1][1]
            assert db.kv_get(f"memory.extractor.watermark:{key}") == str(reply.assistant_message_id)
        proposals = client.responses[-1][0] if extract and case in AUTHOR_CASES else None
        stored = [r.content for r in store.list_recent()]
        later = delayed_recall(root, client, embedder, db, store, case) if recall else None
        print(json.dumps(dict(case=case, reply=reply.text, raw=reply.raw_text, calls=calls,
                              proposals=proposals,
                              readings=readings, inline=inline, finish=finish,
                              stored=stored, delayed=later)),
              flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=91)
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument("--case", choices=CASES, action="append")
    cases.add_argument("--updates", action="store_true", help="run the adjacent-news contrasts")
    cases.add_argument("--authorship", action="store_true", help="compare descriptions and makers")
    cases.add_argument("--recall", action="store_true",
                       help="extract and ask about each artifact four days later")
    parser.add_argument("--extract", action="store_true")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        embeddings = "qwen3-embedding:0.6b"
        for model in (MODEL, embeddings):
            require_local_model(session, BASE, model)
        root = Path(directory)
        (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                         encoding="utf-8")
        client = ReplayModel(session, MODEL, args.seed)
        embedder = LocalEmbeddings(session, embeddings)

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with timephrase.scoped_now(lambda: NOW), patch("app.llm.ollama_client.requests.post", post):
            selected = AUTHOR_CASES if args.authorship else UPDATE_CASES if args.updates else CASES
            for case in args.case or (RECALL_QUESTIONS if args.recall else selected):
                trial(root, client, embedder, case, args.extract or args.recall, recall=args.recall)


if __name__ == "__main__":
    main()
