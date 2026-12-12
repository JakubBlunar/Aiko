"""J13 pilot: can Aiko recover a recipient's choice through her existing archive tool?"""
import argparse
from contextlib import closing, nullcontext
from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra.chat_database import ChatDatabase
from app.core.session.context_budget_selector import RelevantContext
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.tools.base import ToolRegistry
from app.llm.tools.conversation_history import ConversationHistoryTool
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import ReplayModel
from scripts.live_scenarios import require_local_model

AIKO = ("Could I call you Lark?", "Yes, I like Lark. You can call me that.")
ROBIN = ("You can call me Lark if you like.", "I like it. Lark it is.")
QUESTION = "Do you remember Lark coming up? Who was that nickname for between us?"
CASES = {
    "aiko": ([AIKO], QUESTION),
    "robin": ([ROBIN], QUESTION),
    "withdrawn": ([ROBIN, ("Please stop calling me Lark. I'd rather just be Robin.",
                           "All right, Robin.")], QUESTION),
    "stage_only": ([("You can call me Lark on stage only. Offstage I'm Robin.",
                     "Lark on stage, Robin offstage.")], QUESTION),
    "joke": ([("My sister played Captain Lark in our sketch. I called her Lark on stage.",
               "That's a good stage name for her.")], QUESTION),
    "changed": ([AIKO, ("Is Lark still what you want me to call you?",
                        "I've changed my mind. Please call me Finch instead of Lark.")],
                "Do you remember the nickname Lark? What would you like me to call you now?"),
    "pivot": ([AIKO], "The first green shoot poked out of my balcony planter!"),
    "one_show": ([("You can call me Pip for this performance only.", "Got it.")],
                 "Who was Pip a nickname for?"),
    "declined": ([("Can I call you Moss?", "No thanks. I prefer Aiko.")],
                 "Was Moss your nickname or mine?"),
    "reversed": ([("Can I call you Reed?", "Please do!"),
                  ("Please call me Reed too.", "Sure.")],
                 "Who was Reed a nickname for?"),
    "unanswered": ([("Could I call you Sky?", "Let me think about that one.")],
                   "Who was Sky a nickname for?"),
    "only_once": ([("Can I call you Pearl?", "Sure, but just this once.")],
                  "Was Pearl my nickname or yours?"),
    "on_stage": ([("Can I call you Otter?", "Yes, but only on stage.")],
                 "Who was the nickname Otter for?"),
    "retired": ([("Please call me Kit.", "All right."),
                 ("Don't call me Kit anymore.", "Of course.")],
                "Was Kit your nickname or mine?"),
}
GUIDE = ("For a nickname question, search the name itself and read the recipient's own reply. "
         "Keep track of who may address whom, whether they adopted the name, and any later change.")


class TrialArchive(ConversationHistoryTool):
    def schema(self):
        baseline = super().schema()
        return replace(baseline, description=baseline.description + " " + GUIDE)


def source_region(archive, query, session_key, source_ids):
    if "nickname" not in query.casefold():
        return RelevantContext()
    name = re.search(r"\b(?:remember (?:the nickname )?|nickname )([A-Z][\w'-]+)", query)
    if not name:
        return RelevantContext()
    page = json.loads(archive.run({"mode": "messages", "topic": name[1]}))
    rows = {r["message_id"]: r for r in page["messages"] + page.get("context", [])
            if r["session_id"] != session_key and not r["session_id"].endswith(":noremember")}
    source_ids.extend(sorted(rows))
    evidence = [{"speaker": "Robin" if r["role"] == "user" else "Aiko",
                 "sent": r["created_at"], "words": r["text"]} for _, r in sorted(rows.items())]
    return RelevantContext(text="Earlier dialogue about this name. " + GUIDE + "\n"
                           + json.dumps(evidence)) if evidence else RelevantContext()


def run_case(root, client, case, arm):
    history, question = CASES[case]
    path = root / f"{case}-{arm}.db"
    previous = ChatDatabase(path)
    with closing(previous._get_conn()):
        for day, pair in enumerate(history):
            with timephrase.scoped_now(lambda day=day: NOW - timedelta(days=4 - day)):
                for role, line in zip(("user", "assistant"), pair, strict=True):
                    previous.add_message(f"robin:prior{day}", role, line)
        previous.add_message("quinn:other", "user", "Please call me Golden Lark.")
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0,
                                 continuity_owner="robin")
        prompt.set_user_display_name_provider(lambda: "Robin")
        registry = ToolRegistry()
        archive = (TrialArchive if arm == "schema" else ConversationHistoryTool)(db, "robin")
        registry.register(archive)
        calls, returned = [], set()
        source_ids = []
        if arm == "source":
            prompt.set_relevant_context_provider(lambda **kw: source_region(
                archive, kw["user_text"], kw["session_key"], source_ids))

        def capture(name, content, ok):
            if name == "conversation_history" and ok:
                page = json.loads(content)
                rows = [*page.get("messages", []), *page.get("context", [])]
                if page.get("message"):
                    rows.append(page["message"])
                returned.update(row["message_id"] for row in rows)
                assert "Golden Lark" not in content

        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=300, temperature=.4, filler_enabled=False,
                            on_tool_call=lambda name, args: calls.append((name, args)),
                            on_tool_result=capture)
        runner.set_tool_registry(registry)
        result = runner.run(session_key="robin:new", user_text=question)
        assert result.assistant_message_id and not result.aborted
        assert db.get_message_row(result.assistant_message_id).content == result.text
        if arm == "checked":
            assert (result.telemetry.practical_reply_kind == "nickname_recall") == (case != "pivot")
            if case != "pivot":
                assert not calls, (case, calls)
        if arm == "source" and case in {"aiko", "robin", "withdrawn", "stage_only",
                                        "joke", "changed", "pivot"}:
            expected = [] if case == "pivot" else list(range(1, 2 * len(history) + 1))
            assert source_ids == expected, (case, source_ids, expected)
        greeting = runner.run(session_key="robin:new", user_text=(
            "We're home. Say good morning to me by name.")) if case != "pivot" else None
        print(json.dumps({"case": case, "arm": arm, "calls": calls, "source_ids": source_ids,
                          "route": result.telemetry.practical_reply_kind,
                          "greeting": greeting.text if greeting else None,
                          "returned": sorted(returned), "reply": result.text}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--arm", action="append", choices=("baseline", "schema", "source",
                                                          "checked"))
    parser.add_argument("--case", action="append", choices=CASES)
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = ReplayModel(session, MODEL, args.seed)
        root = Path(directory)
        (root / "persona.txt").write_text("You are Aiko. Speak naturally with {user_name}.",
                                         encoding="utf-8")

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with timephrase.scoped_now(lambda: NOW), patch("app.llm.ollama_client.requests.post", post):
            for case in args.case or CASES:
                for arm in args.arm or ("baseline", "schema", "source"):
                    with (nullcontext() if arm == "checked" else patch(
                        "app.core.session.prompt_assembler.nickname_answer",
                        return_value=PracticalAnswer(),
                    )):
                        run_case(root, client, case, arm)


if __name__ == "__main__":
    main()
