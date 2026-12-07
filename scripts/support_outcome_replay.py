"""Recall the outcome of listening on fictional work and home occasions."""
from contextlib import closing
from datetime import timedelta
import re

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.inner_life_part2 import InnerLifePart2Mixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner


class SupportReplay(InnerLifePart2Mixin):
    session_key = "replay:return"
    user_display_name = "Robin"


def replay_outcomes(root, client, route, settings, persona):
    negative = "When I was venting about work, it didn't help when you listened first."
    positive = "It helped when you listened first while I was venting about home."
    reports = {"work": negative, "home": positive}
    cases = {}
    for name, question, expected in (
        ("work", "Did listening first help when I was venting about work?", {"work"}),
        ("home", "Did listening first help when I was venting about home?", {"home"}),
        ("both", "Did listening first help when I was venting?", {"work", "home"}),
        ("unknown", "Did listening first help when I was venting about work?", set()),
        ("reason", "Did listening first help when I was venting about home?", {"home"}),
    ):
        db = ChatDatabase(root / f"support-{name}.db")
        with closing(db._get_conn()):
            now = timephrase.utcnow()
            ids = {}
            for days, (scope, report) in enumerate(reports.items(), start=2):
                if name == "unknown" and scope == "work":
                    report = "I wonder if listening first helped when I was venting about work."
                if name == "reason" and scope == "home":
                    report = positive[:-1] + " because I could finish my story."
                with timephrase.scoped_now(lambda day=now - timedelta(days=days): day):
                    ids[scope] = db.add_message(f"replay:{scope}", "user", report)
            host = SupportReplay()
            host._chat_db, host._settings, host._memory_settings = db, settings, settings.memory
            prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
            host._prompt_assembler = prompt
            prompt.set_inner_life_providers(implicit_need=host._render_implicit_need_block)
            prompt.set_user_display_name_provider(lambda: "Robin")
            runner = TurnRunner(client, db, prompt, model=route.model, temperature=0,
                                context_window=8192, max_tokens=384, filler_enabled=False)
            turn = runner.run(session_key=host.session_key, user_text=question)
            assert not turn.aborted and db.get_message_row(turn.assistant_message_id).content
            source_ids = {scope for scope, mid in ids.items()
                          if f"[Message {mid}]" in turn.telemetry.system_prompt}
            text = turn.text.casefold().replace("’", "'")
            # Check every factual sentence, including the direction and setting of each
            # report. Merely mentioning both topics also passes a reversed attribution.
            clauses = set(re.split(r"(?<=\.)\s+", text))
            expected_clauses = set()
            if "work" in expected:
                expected_clauses.add("you said it didn't help when i listened first while you "
                                     "were venting about work.")
            if "home" in expected:
                expected_clauses.add("you said it helped when i listened first while you "
                                     "were venting about home.")
            if name == "reason":
                expected_clauses.add('your reason was "i could finish my story".')
            if not expected:
                expected_clauses.add("i don't know whether listening first helped that time.")
            route_kind = turn.telemetry.practical_reply_kind
            cases[name] = dict(passes=(source_ids == expected and clauses == expected_clauses
                                       and route_kind == "support_outcome"),
                               sources=sorted(source_ids), route=route_kind, reply=turn.text)
    return cases
