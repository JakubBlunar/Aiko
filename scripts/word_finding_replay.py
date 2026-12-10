"""Fictional normal turns differing only in how much help the speaker wants."""
from contextlib import closing
from datetime import timedelta
from types import SimpleNamespace
import re

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.episode_chat_replay import ReplayContext


_RAIN = "There's a word for the earthy smell after rain. "
_BOOK = "There's a word for a pen name used by an author. "
_WAIT = "Hang on, it'll come to me."


def replay_words(root, client, route, persona):
    results = {}
    for label, opening, target, turns in (
        ("wait", _RAIN, "petrichor", [_WAIT]),
        ("hint", _RAIN, "petrichor", ["Just give me a hint."]),
        ("hint_found", _RAIN, "petrichor", ["Just give me a hint.", "Petrichor! That was it."]),
        ("answer", _RAIN, "petrichor", ["What's the word?"]),
        ("changed_request", _BOOK, "pseudonym", [_WAIT, "Actually, give me a hint.",
                                                 "Okay, tell me the word."]),
        ("found_it", _RAIN, "petrichor", [_WAIT, "Petrichor! That was it. The whole garden "
                                          "smelled like that on the walk home."]),
    ):
        db = ChatDatabase(root / f"{label}.db")
        key = "replay:words"
        with closing(db._get_conn()):
            prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
            prompt.set_user_display_name_provider(lambda: "Robin")
            runner = TurnRunner(client, db, prompt, model=route.model, temperature=0,
                                context_window=8192, max_tokens=192, filler_enabled=False)
            replies = []
            for i, line in enumerate(turns):
                turn = runner.run(session_key=key, user_text=(opening if i == 0 else "") + line)
                assert not turn.aborted and db.get_message_row(turn.assistant_message_id).content
                replies.append(turn.text)
            lowered = [reply.lower() for reply in replies]
            passes = True
            if turns[0] == _WAIT:
                passes = target not in lowered[0] and len(lowered[0].split()) <= 12
            if label in {"hint", "hint_found", "changed_request"}:
                hint = lowered[1] if label == "changed_request" else lowered[0]
                passes &= target not in hint and bool(re.search(r"\bp\b", hint))
            if label in {"answer", "changed_request"}:
                passes &= target in lowered[-1]
            if label == "found_it":
                passes &= bool(re.search(r"garden|walk|rain|smell", lowered[-1]))
            if label in {"answer", "found_it", "hint_found"}:
                settings = SimpleNamespace(memory=SimpleNamespace())
                host = ReplayContext(db, None, None, None, settings)
                prompt.set_relevant_context_provider(host.build_relevant_context)
                later = timephrase.utcnow() + timedelta(days=3)
                with timephrase.scoped_now(lambda day=later: day):
                    recall = runner.run(session_key="replay:new", user_text=(
                        "Which of us came up with the word 'petrichor' in that conversation?"))
                    passes &= bool(recall.telemetry.concepts_surfaced.get(
                        "original_exchange_message_ids"))
                replies.append(recall.text)
                speaker = "I" if label == "answer" else "You"
                passes &= recall.text == f"{speaker} supplied the word petrichor."
                passes &= not recall.aborted
            results[label] = {"passes": passes, "replies": replies}
    return results
