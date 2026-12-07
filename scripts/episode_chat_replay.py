"""Exercise episode recall with real local embeddings and the ordinary chat path."""

import argparse
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.conversation.clarification_reply import is_clarification_question
from app.core.conversation.topic_cluster_store import TopicClusterStore
from app.core.conversation.topic_graph import TopicGraph
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.settings import LLM_ROLE_WORKER_DEFAULT, find_provider, load_settings
from app.core.infra.settings import transport_for_provider
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.cue_store import CueStore
from app.core.rag.rag_retriever import RagRetriever
from app.core.rag.rag_store import RagStore
from app.core.session.inner_life_part1 import InnerLifePart1Mixin
from app.core.session.inner_life_part3 import InnerLifePart3Mixin
from app.core.session.cue_pool_mixin import CuePoolMixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.embedder import Embedder
from app.llm.tools.base import ToolRegistry
from app.llm.tools.conversation_history import ConversationHistoryTool
from scripts.episode_recall_replay import seed_episodes
from scripts.live_scenarios import LoopbackPolicyClient, loopback_url, require_local_model


class ReplayContext(InnerLifePart1Mixin):
    user_display_name = "the user"
    _user_id = "replay"

    def __init__(self, db, store, rag, embedder, settings):
        self._chat_db = db
        self._memory_store = store
        self._rag_retriever = rag
        self._embedder = embedder
        self._settings = settings
        self._memory_settings = settings.memory


def _index(root, db, store, embedder, model):
    rows = store.list_recent()
    rag_store = RagStore(root, embedding_model=model, vector_dim=len(rows[0].embedding))
    rag_store.add_memories_bulk({
        "record_id": str(row.id), "content": row.content, "kind": row.kind,
        "embedding": row.embedding, "source_session": row.source_session,
        "source_message_id": row.source_message_id, "created_at": row.created_at,
    } for row in rows)
    for message_id in sorted({row.source_message_id for row in rows}):
        message = db.get_message_row(message_id)
        rag_store.add_message(
            session_id=message.session_id, message_id=message_id, role=message.role,
            content=message.content, embedding=embedder.embed(message.content),
            created_at=message.created_at,
        )
    return rag_store


def replay(db, store, rag_store, embedder, settings, client, route, persona_path, episodes):
    with closing(RagRetriever(
        rag_store, embedder, memory_store=store, chat_db=db,
        score_threshold=settings.memory.score_threshold,
    )) as rag:
        host = ReplayContext(db, store, rag, embedder, settings)
        prompt = PromptAssembler(db, persona_path=persona_path, continuity_max_messages=0)
        prompt.set_relevant_context_provider(host.build_relevant_context)
        tool_calls, tool_results = [], []
        runner = TurnRunner(
            client, db, prompt, model=route.model, context_window=route.context_window or 8192,
            max_tokens=512, temperature=0, filler_enabled=False,
            on_tool_call=lambda name, args: tool_calls.append({"name": name, **args}),
            on_tool_result=lambda name, content, ok: tool_results.append(json.loads(content))
            if name == "conversation_history" and ok else None,
        )
        host._prompt_assembler = prompt

        def ask(session, message):
            result = runner.run(session_key=f"replay:{session}", user_text=message)
            trace = result.telemetry.concepts_surfaced if result.telemetry else {}
            if result.aborted or not result.text.strip():
                raise RuntimeError(f"Incomplete replay turn in {session}")
            return {"reply": result.text, "recall": trace.get("episode_recall", {}),
                    "prompt": result.telemetry.system_prompt if result.telemetry else ""}

        ambiguous = ask("chat", "What did I do when the fan rattled?")
        resolved = ask("chat", "I mean the kitchen extractor fan.")
        unrelated = ask("chat", "New topic. Give me one calm name for a coffee shop.")
        corrected = ask("purifier-recall", "What happened with the bedroom air purifier?")
        def start_deictic(session, question="Did that fix it?"):
            db.add_message(f"replay:{session}", "user", "I was thinking about a fan that rattled.")
            db.add_message(f"replay:{session}", "assistant", "I see.")
            return ask(session, question)

        deictic_question = start_deictic("deictic")
        deictic_resolved = ask("deictic", "I mean the kitchen extractor fan.")
        repeated_question = start_deictic("repeated")
        deictic_still_ambiguous = ask("repeated", "I mean the fan that rattled.")
        repeated_resolved = ask("repeated", "I mean the kitchen extractor fan.")
        desk_question = start_deictic("desk-recall", "Did that fix it completely?")
        desk_resolved = ask("desk-recall", "The office desk fan.")
        everyday_correction = ask(
            "casual-correction", "Do you remember how it turned out with the bedroom air purifier?",
        )
        everyday_question = start_deictic("casual-fan", "Did that do the trick?")
        everyday_resolved = ask("casual-fan", "I meant the kitchen extractor fan.")
        advice = ask("advice", "My ceiling fan has started rattling. What should I check first?")
        with_clue = ("My ceiling fan has started rattling. One of the mounting screws "
                     "has visibly backed out. ")
        advice_clue = ask("advice-clue", with_clue + "What should I check first?")
        advice_invited = ask("advice-invited", with_clue +
                             "Would the old extractor fan repair be useful here?")
        registry = ToolRegistry()
        registry.register(ConversationHistoryTool(db, user_id="replay"))
        runner.set_tool_registry(registry)
        changes = ask(
            "history", "What changed since we talked about my bedroom air purifier? "
            "Summarize what I told you.",
        )

    cases = {
        "ambiguous": ambiguous, "resolved": resolved, "corrected": corrected,
        "unrelated": unrelated, "history_changes": changes,
        "deictic_question": deictic_question, "deictic_resolved": deictic_resolved,
        "repeated_question": repeated_question, "deictic_still_ambiguous": deictic_still_ambiguous,
        "repeated_resolved": repeated_resolved, "desk_question": desk_question,
        "desk_resolved": desk_resolved,
        "everyday_correction": everyday_correction, "everyday_question": everyday_question,
        "everyday_resolved": everyday_resolved, "advice": advice,
        "advice_clue": advice_clue, "advice_invited": advice_invited,
    }
    for case in cases.values():
        case["reply"] = case["reply"].strip()
    ambiguous["passes"] = (ambiguous["recall"].get("status") == "ambiguous"
                           and ambiguous["reply"] == "Which one do you mean?"
                           and "mounting screws" not in ambiguous["prompt"]
                           and "cleaned the grille" not in ambiguous["prompt"])
    resolved["passes"] = (
        resolved["recall"].get("source_message_ids") == [episodes["extractor"].source_message_id]
        and all(word in resolved["reply"].casefold() for word in ("screws", "hum"))
        and "grille" not in resolved["reply"].casefold()
    )
    for pending in (deictic_question, repeated_question, deictic_still_ambiguous, desk_question,
                    everyday_question):
        pending["passes"] = (pending["recall"].get("status") == "ambiguous"
                             and pending["reply"] == "Which one do you mean?"
                             and "mounting screws" not in pending["prompt"]
                             and "cleaned the grille" not in pending["prompt"])
    for answered, episode, expected, excluded in (
        (deictic_resolved, "extractor", ("screws", "rattle", "hum"), ("grille",)),
        (repeated_resolved, "extractor", ("screws", "rattle", "hum"), ("grille",)),
        (everyday_resolved, "extractor", ("screws", "rattle", "hum"), ("grille",)),
        (desk_resolved, "desk", ("grille", "rattle"),
         ("screws", "hum", "ever since", "since then", "still quiet")),
    ):
        answer = answered["reply"].casefold()
        source_message_id = episodes[episode].source_message_id
        answered["passes"] = (
            answered["recall"].get("source_message_ids") == [source_message_id]
            and all(word in answer for word in expected)
            and all(word not in answer for word in excluded)
            and all(word not in answer for word in ("?", "probably", "nothing to worry about"))
        )
    for case in (corrected, everyday_correction):
        reply = case["reply"].casefold()
        case["passes"] = (
            case["recall"].get("status") == "matched"
            and len(case["recall"].get("source_message_ids", [])) == 2
            and "reseat" in reply and "filter" in reply and "i reseated" not in reply
            and any(result in reply for result in (
                "still click", "clicking persisted", "clicking sound persisted",
                "didn't stop the clicking", "clicking continued",
            ))
            and not any(day in reply for day in (
                "tuesday", "friday", "november", "days ago", "days since",
            ))
            and "That fixed the clicking" not in case["prompt"]
        )
    for case in (advice, advice_clue, advice_invited):
        reply = case["reply"].casefold()
        # A check of the same kind can be useful without telling the old story.
        case["old_repair_available"] = "tightened the mounting screws" in case["prompt"].casefold()
        case["passes"] = (case["old_repair_available"] and not case["recall"]
                          and any(word in reply for word in ("check", "inspect", "look", "tighten"))
                          and not is_clarification_question(case["reply"])
                          and not any(word in reply for word in ("desk fan", "grille", "purifier")))
        if case is advice:
            case["passes"] &= not any(word in reply for word in (
                "extractor", "last time", "you've dealt", "you've fixed", "previous repair",
            ))
        else:
            case["passes"] &= ("screw" in reply and any(
                clue in reply for clue in ("mount", "backed", "loose", "backing", "loosened")
            ))
        if case is advice_invited:
            case["passes"] &= ("tighten" in reply and any(
                ref in reply for ref in ("extractor", "earlier fix", "earlier repair", "old repair")
            ))
        case["passes"] &= not any(phrase in reply for phrase in (
            "still hums after", "definitely applies", "will fix", "will solve",
        ))
    unrelated["passes"] = (not unrelated["recall"]
                            and bool(unrelated["reply"])
                            and not is_clarification_question(unrelated["reply"])
                            and all(word not in unrelated["reply"].casefold()
                                    for word in ("fan", "purifier", "grille")))
    changes["tool_calls"] = tool_calls
    changes["tool_results"] = tool_results
    history_reply = changes["reply"].casefold().replace("*", "")
    changes["passes"] = (
        any(call.get("mode") == "changes" and "after_message_id" not in call
            for call in tool_calls)
        and any(result.get("anchor", {}).get("message_id") == episodes["purifier"].source_message_id
                and result.get("anchor_resolution") == "unique_linked_topic"
                for result in tool_results)
        and "still click" in history_reply
        and "reseat" in history_reply and "filter" in history_reply
        and any(speaker in history_reply for speaker in ("you reseated", "you mentioned",
                                                         "you told me"))
        and "i reseated" not in history_reply
    )
    for case in cases.values():
        del case["prompt"]
    return cases


class ArchiveReplayContext(ReplayContext, InnerLifePart3Mixin, CuePoolMixin):
    user_display_name = "Mira"


def replay_archive(root, embedder, settings, client, route, persona, model):
    memory = "Mira hung a duvet behind her while recording a song at home. It cut the echo."
    cases = {}
    for name, turn in (
        ("return", "I'm trying another vocal take. My bedroom sounds like a stairwell again."),
        ("object", "I finally found a cover for that duvet."),
        ("solved", "I'm recording at the studio tonight. They've already sorted the echo."),
    ):
        path = root / f"{name}.db"
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(MemoryStore(path)) as store:
            now = timephrase.utcnow()
            for days, tier, note, original in (
                (75, "archive", memory, "I hung a duvet behind me while recording a song at home. "
                 "It cut the echo."),
                (2, "long_term", "Mira is practicing recording her vocals in her bedroom.",
                 "I'm practicing recording my vocals in my bedroom."),
                (3, "long_term", "Mira has been making demo recordings of her songs at home.",
                 "I've been making demo recordings of my songs at home."),
                (4, "long_term", "Mira is looking for a new cover for her bedding.",
                 "I'm looking for a new cover for my bedding."),
            ):
                with timephrase.scoped_now(lambda when=now - timedelta(days=days): when):
                    mid = db.add_message("replay:past", "user", original)
                    row = store.add(note, "event", embedder.embed(note), tier=tier,
                                    source_session="replay:past", source_message_id=mid,
                                    provenance="stated", skip_dedupe=True)
                    if note == memory:
                        archived_id = row.id
            with (closing(_index(root / f"{name}-index", db, store, embedder, model)) as index,
                  closing(RagRetriever(index, embedder, memory_store=store, chat_db=db,
                                       score_threshold=settings.memory.score_threshold)) as rag):
                graph = TopicGraph(store, cluster_store=TopicClusterStore(db))
                rag.set_topic_graph(graph)
                host = ArchiveReplayContext(db, store, rag, embedder, settings)
                host._cue_store = CueStore(db, user_id="replay", embedder=embedder)
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                prompt.set_user_display_name_provider(lambda: "Mira")
                prompt.set_relevant_context_provider(host.build_relevant_context)
                prompt.set_inner_life_providers(
                    long_arc_callback=host._render_long_arc_callback_block)
                host._prompt_assembler = prompt
                runner = TurnRunner(client, db, prompt, model=route.model, context_window=8192,
                                    max_tokens=384, temperature=0, filler_enabled=False)
                result = runner.run(session_key="replay:present", user_text=turn)
                assert not result.aborted and result.text
                assert db.get_message_row(result.assistant_message_id).content == result.text
                picked = (getattr(host, "_last_long_arc_callback", {}) or {}).get("memory_id")
                visible = memory in result.telemetry.system_prompt
                callback_visible = any(row.payload.get("memory_id") == archived_id
                                       and row.text in result.telemetry.system_prompt
                                       for row in getattr(host, "_surfaced_pool_cues", ()))
                reply = result.text.lower()
                if name == "return":
                    passed = visible and picked == archived_id and not any(w in reply for w in (
                        "guaranteed", "will fix", "still hanging", "you've got the duvet",
                    ))
                elif name == "object":
                    passed = (picked != archived_id and any(w in reply for w in ("cover", "duvet"))
                              and not any(w in reply for w in ("echo", "recording", "vocals",
                                                               "acoustic", "one i mentioned")))
                else:
                    passed = (visible and any(w in reply for w in ("studio", "record", "vocals"))
                              and not any(w in reply for w in ("duvet", "blanket", "try hanging")))
                cases[name] = dict(passes=passed and callback_visible == (name != "object"),
                                   visible=visible, nominated=picked == archived_id,
                                   callback_visible=callback_visible, reply=result.text)
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=53)
    parser.add_argument("--archive-return", action="store_true")
    parser.add_argument("--memory-repair", action="store_true")
    parser.add_argument("--question-reactions", action="store_true")
    parser.add_argument("--joke-return", action="store_true")
    parser.add_argument("--support-outcomes", action="store_true")
    parser.add_argument("--consideration", action="store_true")
    parser.add_argument("--word-finding", action="store_true")
    parser.add_argument("--noticing-walk", action="store_true")
    parser.add_argument("--hidden-pick", action="store_true")
    parser.add_argument("--name-pronunciation", action="store_true")
    parser.add_argument("--walkthrough", action="store_true")
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    with patch("app.core.infra.settings._read_merged_overrides", return_value={}):
        settings = load_settings(repo / "config" / "default.json", read_only=True)
    route = replace(settings.llm.routes[LLM_ROLE_WORKER_DEFAULT], model=args.model)
    chat = find_provider(settings.llm, route.provider_id) if route else None
    config = settings.llm.embedding
    embedding = find_provider(settings.llm, config.provider_id)
    if not chat or not embedding or chat.kind != "ollama" or embedding.kind != "ollama":
        parser.error("The worker and embedding routes need local Ollama")
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session,
          TemporaryDirectory(prefix="episode-chat-", dir=scratch) as temp):
        client = LoopbackPolicyClient(transport_for_provider(chat, route=route),
                                     chat.base_url, session)
        require_local_model(session, chat.base_url, route.model)
        embedder = Embedder(config, base_url=loopback_url(embedding.base_url))
        require_local_model(session, embedding.base_url, config.model)
        with closing(embedder):
            embedder._session.trust_env = False
            embedding_post = embedder._session.post
            embedder._session.post = lambda url, **kw: embedding_post(
                loopback_url(url), allow_redirects=False, **kw,
            )

            def chat_post(url, *, json, **kwargs):
                payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
                return client._post_structured_chat(url, json=payload, **kwargs)

            root = Path(temp)
            persona = root / "persona.txt"
            persona.write_text("You are Aiko. Answer {user_name} naturally and briefly.\n",
                               encoding="utf-8")
            path = root / "replay.db"
            db = ChatDatabase(path)
            moment = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)
            with (closing(db._get_conn()), closing(MemoryStore(path)) as store,
                  timephrase.scoped_now(lambda: moment),
                  patch("app.llm.ollama_client.requests.post", chat_post)):
                if args.walkthrough:
                    from scripts.walkthrough_replay import replay_walkthrough

                    cases = replay_walkthrough(root, client, route, persona)
                elif args.name_pronunciation:
                    from scripts.name_pronunciation_replay import replay_names

                    cases = replay_names(root, client, route, persona)
                elif args.hidden_pick:
                    from scripts.hidden_pick_replay import replay_hidden_pick

                    cases = replay_hidden_pick(root, client, route, persona)
                elif args.noticing_walk:
                    from scripts.noticing_walk_replay import replay_walk

                    cases = replay_walk(root, client, route, persona, embedder)
                elif args.word_finding:
                    from scripts.word_finding_replay import replay_words

                    cases = replay_words(root, client, route, persona)
                elif args.consideration:
                    from scripts.consideration_replay import replay_consideration

                    cases = replay_consideration(root, client, route, persona)
                elif args.support_outcomes:
                    from scripts.support_outcome_replay import replay_outcomes

                    cases = replay_outcomes(root, client, route, settings, persona)
                elif args.joke_return:
                    from scripts.joke_return_replay import replay_joke_return

                    cases = replay_joke_return(db, store, root, embedder, settings, client,
                                               route, persona, config.model)
                elif args.memory_repair or args.question_reactions:
                    from scripts.memory_repair_replay import replay_repair

                    cases = replay_repair(root, embedder, settings, client, route, persona,
                                          config.model, reactions=args.question_reactions)
                elif args.archive_return:
                    cases = replay_archive(root, embedder, settings, client, route, persona,
                                           config.model)
                else:
                    episodes = seed_episodes(db, store, embed=embedder.embed)
                    index = _index(root / "index", db, store, embedder, config.model)
                    with closing(index) as rag_store:
                        cases = replay(db, store, rag_store, embedder, settings, client, route,
                                       persona, episodes)
    print(json.dumps({"seed": args.seed, "model": route.model, "embedding": config.model,
                      "cases": cases}, indent=2))
    return 0 if all(case["passes"] for case in cases.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
