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


def _runner(db, client, route, settings, persona):
    host = SupportReplay()
    host._chat_db, host._settings, host._memory_settings = db, settings, settings.memory
    prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
    host._prompt_assembler = prompt
    prompt.set_inner_life_providers(implicit_need=host._render_implicit_need_block)
    prompt.set_user_display_name_provider(lambda: "Robin")
    return host, TurnRunner(client, db, prompt, model=route.model, temperature=0,
                            context_window=8192, max_tokens=384, filler_enabled=False)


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
            host, runner = _runner(db, client, route, settings, persona)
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
    for label, ending, expected_mode in (
        ("occasion", "That didn't help this time.", "witness"),
        ("requested_ideas", "That didn't help this time. Next time I vent about work, "
         "I want ideas.", "problem_solve"),
        ("no_feedback", "That's everything.", "witness"),
    ):
        db = ChatDatabase(root / f"{label}.db")
        with closing(db._get_conn()):
            earlier = timephrase.utcnow() - timedelta(days=3)
            with timephrase.scoped_now(lambda day=earlier: day):
                db.add_message("replay:old", "user", "When I vent, please listen first.")
                ids = [db.add_message("replay:old", role, message) for role, message in (
                    ("user", "I need to vent about work. The gallery lost my display stand."),
                    ("assistant", "That sounds rough. I'm listening."), ("user", ending),
                )]
            host, runner = _runner(db, client, route, settings, persona)
            vent = runner.run(session_key=host.session_key, user_text=(
                "I need to vent about work. The gallery moved my rehearsal again."))
            mode = host._last_implicit_need["mode"]
            recall = runner.run(session_key=host.session_key, user_text=(
                "Did listening first help when I was venting about work?"))
            refs = host._last_implicit_need.get("source_message_ids", [])
            known = label != "no_feedback"
            suggests_action = re.search(
                r"\b(?:you (?:could|should)|try asking|help draft|send (?:a|them)|"
                r"ask (?:them|the gallery) (?:to|for))\b", vent.text, re.I)
            cases[label] = dict(passes=bool(
                not vent.aborted and vent.text and mode == expected_mode and not recall.aborted
                and (expected_mode == "problem_solve" or not suggests_action)
                and refs == (ids if known else [])
                and ("didn't help" if known else "don't know") in recall.text
                and recall.telemetry.practical_reply_kind == "support_outcome"),
                mode=mode, reply=vent.text, recalled=recall.text, sources=refs)
    for label, line, expected in (
        ("benefit", "When I vented, you listened first. That really helped.", "it helped"),
        ("miss", "When I vented about work, you listened first. That didn't help.", "didn't help"),
        ("tried", "When I vented, you listened first.", "don't know"),
        ("lighter", "That's such a funny cat!", "don't know"),
        ("other", "When I vented, my brother listened first. That helped.", "don't know"),
    ):
        db = ChatDatabase(root / f"report-{label}.db")
        with closing(db._get_conn()):
            now = timephrase.utcnow()
            with timephrase.scoped_now(lambda now=now: now - timedelta(days=6)):
                db.add_message("replay:old", "user", "When I vent about work, please listen first.")
            with timephrase.scoped_now(lambda now=now: now - timedelta(days=4)):
                mid = db.add_message("replay:more", "user", line)
            host, runner = _runner(db, client, route, settings, persona)
            question = "What helped when I vented? Did I say listening first worked?"
            turn = runner.run(host.session_key, question)
            refs = host._last_implicit_need.get("source_message_ids", [])
            cases[label] = dict(passes=bool(
                not turn.aborted and db.get_message_row(turn.assistant_message_id).content
                == turn.text and expected in turn.text
                and refs == ([] if expected == "don't know" else [mid])
                and turn.telemetry.practical_reply_kind == "support_outcome"),
                sources=refs, reply=turn.text)
    return cases
