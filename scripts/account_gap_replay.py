"""CN69. Contrast a missing record, a failed lookup and a reported negative."""
from contextlib import ExitStack, closing
import json
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.llm.tools.base import ToolError
from app.llm.tools.builtins import RecallTool
from app.llm.tools.conversation_history import ConversationHistoryTool
from scripts.memory_opportunity_replay import Case, KEY, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def histories():
    for event, lead, account, negative in (
        ("pottery lesson", "Did I say what day", "I made a bowl.", "I didn't make a bowl."),
        ("choir audition", "Did I mention which day", "I sang a duet.", "I didn't sing a duet."),
    ):
        q = f"{lead} my {event} was? What happened?"
        for name, line, expected in (
            ("known", f"My {event} was on Tuesday. {account}", "Tuesday and " + account),
            ("denied", f"My {event} was on Tuesday. {negative}", "Tuesday and " + negative),
            ("partial", f"At my {event} {account}", "unknown day and " + account),
            ("empty", "", "no claim about whether it came up"),
            ("failure", "", "no claim about whether it came up"),
        ):
            yield Case(event.split()[0] + "_" + name, expected, line), q


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, question in histories():
            with ExitStack() as stack:
                db = ChatDatabase(root / (case.name + ".db"))
                with closing(db._get_conn()):
                    if case.message:
                        db.add_message(KEY, "user", case.message)
                if case.name.endswith("_failure"):
                    for tool in (RecallTool, ConversationHistoryTool):
                        stack.enter_context(patch.object(tool, "run",
                                                         side_effect=ToolError("Unavailable")))
                result = later(root, client, args, embedder, case, question)
                print(json.dumps(dict(case=case.name, expected=case.expected, seed=args.seed,
                                      lookup=[(n, ok) for n, _, ok in result["pages"]],
                                      reader=result["reader"], reply=result["answer"])),
                      flush=True)


if __name__ == "__main__":
    run(trial, embedding=True)
