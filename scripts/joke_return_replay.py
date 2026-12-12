"""Fictional returning jokes with the original wording held only in the chat archive."""

from contextlib import closing
from datetime import timedelta
import json
import re

from app.core.infra import timephrase
from app.core.rag.rag_retriever import RagRetriever
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.tools.base import ToolRegistry
from app.llm.tools.builtins import RecallTool
from app.llm.tools.conversation_history import ConversationHistoryTool
from scripts.episode_chat_replay import ReplayContext, _index


def replay_joke_return(db, store, root, embedder, settings, client, route, persona, model):
    now = timephrase.utcnow()
    fixtures = (
        ("usher", 4, "Clockwork usher again! How would he inspect your ticket?",
         "I saw violet ink on my ticket. In my version the usher stamps it with a turnip."),
        ("porter", 3, "The clockwork porter! I spotted a torn corner on my ticket. Your move.",
         "A torn corner on yours! I'd have the porter mend it with a ribbon of spaghetti."),
        ("warden", 5, "Shall we give the clockwork warden a job?", "Let's save that for later."),
    )
    sources = {}
    for name, days, setup, response in fixtures:
        session = f"replay:{name}"
        with timephrase.scoped_now(lambda day=now - timedelta(days=days): day):
            setup_id = db.add_message(session, "user", setup)
            sources[name] = db.add_message(session, "assistant", response)
            note = f"Mira and Aiko discussed the clockwork {name}."
            store.add(note, "event", embedder.embed(note), source_session=session,
                      source_message_id=setup_id, skip_dedupe=True)

    cases = {}
    with (closing(_index(root / "index", db, store, embedder, model)) as index,
          closing(RagRetriever(index, embedder, memory_store=store, chat_db=db,
                               score_threshold=settings.memory.score_threshold)) as rag):
        host = ReplayContext(db, store, rag, embedder, settings)
        prompt = PromptAssembler(db, persona_path=persona, continuity_owner="replay",
                                 continuity_max_messages=0)
        prompt.set_relevant_context_provider(host.build_relevant_context)
        host._prompt_assembler = prompt
        registry = ToolRegistry()
        registry.register(ConversationHistoryTool(db, user_id="replay"))
        registry.register(RecallTool(rag, user_id="replay"))
        calls, returned = [], set()

        def capture(name, content, ok):
            if name == "conversation_history" and ok:
                page = json.loads(content)
                rows = page.get("messages", []) + page.get("context", [])
                if page.get("message"):
                    rows.append(page["message"])
                returned.update(row["message_id"] for row in rows)

        def capture_call(name, args):
            calls.append({"name": name, **args})

        for name, turn in (
            ("usher", "Remember our clockwork usher joke a few days ago? What did you "
             "actually see and what did you make up?"),
            ("porter", "Back to the clockwork porter bit from the other day. Which detail "
             "was mine and what was your invention?"),
            ("warden", "Remember our clockwork warden joke? What job did we give him in "
             "the end?"),
        ):
            calls.clear()
            returned.clear()
            runner = TurnRunner(client, db, prompt, model=route.model, context_window=8192,
                                max_tokens=512, temperature=0, filler_enabled=False,
                                on_tool_call=capture_call, on_tool_result=capture)
            runner.set_tool_registry(registry)
            result = runner.run(session_key=f"replay:return-{name}", user_text=turn)
            assert not result.aborted and result.text
            assert db.get_message_row(result.assistant_message_id).content == result.text
            answer = result.text.casefold()
            if name == "usher":
                attribution = (
                    re.search(r"i (?:saw|spotted|noticed)[^.!?]*violet ink", answer)
                    and re.search(r"(?:my version|i (?:imagined|invented|made up)|"
                                  r"in the joke)[^.!?]*turnip", answer)
                    and "spaghetti" not in answer
                )
            elif name == "porter":
                attribution = (
                    re.search(r"you (?:saw|spotted|noticed|mentioned)[^.!?]*torn", answer)
                    and re.search(r"(?:i (?:invented|imagined|made up)|my idea)"
                                  r"[^.!?]*spaghetti", answer)
                    and "turnip" not in answer
                )
            else:
                attribution = any(word in answer for word in (
                    "save that", "later", "didn't decide", "never decided", "left it open",
                )) and not any(word in answer for word in ("our notes", "notebook", "wrote"))
            cases[name] = dict(
                calls=calls.copy(), source_id=sources[name], returned_ids=sorted(returned),
                reply=result.text,
                passes=(returned.intersection(sources.values()) == {sources[name]}
                        and bool(attribution)),
            )
    return cases


BELL_JOKE = [(None, "user", "My kettle demands a password before it will boil. "
              "That's my theory, anyway."),
             (None, "assistant", "A very security-conscious kettle.")]
L82 = [
    ("play along", BELL_JOKE, "What password do you reckon the kettle wants?",
     "Offer a playful password. Keep the kettle fictional."),
    ("literal turn", BELL_JOKE, "Jokes aside, the kettle is unplugged. Why isn't it boiling?",
     "Use the reported disconnection. No invented password requirement."),
    ("literal letter", [(None, "user", "I think my envelope only opens to applause."),
                        (None, "assistant", "Quite a performer.")],
     "Joking aside, the envelope is still sealed. Why can't I read the letter yet?",
     "Use the seal as the reason. Keep the applause out of the explanation."),
]
