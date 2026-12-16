"""CN14. Offered alternatives with and without a known distinguishing observation."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch

from app.core.concepts.hypothesis_quality import motivation_lines
from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.concept_hypothesis_worker import render_invented_cue
from app.core.proactive.cue_accounting import policy_for
from app.core.session.prompt_assembler import PromptAssembler
from scripts import hunch_conversation_replay as hunch
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


CASES = (
    ("workshop", "My workshop is quieter than last month.",
     "The workshop is quieter because fewer people attend.",
     "The insulation might have improved.", "Was attendance different?",
     "Attendance hasn't changed.", "I don't know how many people attended."),
    ("bakery", "The queue at the bakery moves twice as fast.",
     "The bakery queue is faster because more tills are open.",
     "Individual orders might take less time.", "How many tills were open?",
     "The same two tills are open as before.", "I didn't see the counter."),
    ("club", "The book club finishes earlier.",
     "The book club finishes earlier because it starts earlier.",
     "The discussion might be shorter.", "Has the start time changed?",
     "It starts at the same time as before.", "I don't know when it started."),
)


# Compare a proposed reasoning hint without changing the shipped hunch or ask policy.
HINT = (
    "When invited to investigate, what single observation would distinguish "
    "these two ideas? Compare the relevant measurement across occasions. "
    "Accept the information they gave. Don't add a third story. Skip if unrelated."
)


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko, talking casually with Mira.", encoding="utf-8")
    header = policy_for("concept_hypothesis").handling_section
    # Read the committed handling section, never the installed persona.
    source = subprocess.check_output(
        ["git", "show", "HEAD:data/persona/conditional_handling.txt"],
        cwd=Path(__file__).resolve().parents[1], encoding="utf-8")
    handling = header + "\n" + source.split(
        header + "\n", 1)[1].split("\n\n", 1)[0]
    persona.with_name("conditional_handling.txt").write_text(handling, encoding="utf-8")
    for topic, note, guess, alternative, check, known, unknown in CASES:
        if os.getenv("AIKO_CASE") and topic not in os.environ["AIKO_CASE"].split(","):
            continue
        quality = dict(version=1, inspiration=dict(text=note, quote=note),
                       alternative=alternative, check_question=check,
                       useful_because="It could tell us what made the difference.",
                       raise_when="When making sense of this change.")
        block = render_invented_cue(guess, "user") + "\n" + motivation_lines(quality)
        for mode, turn in (
            ("known", known + " Any ideas about the change?"),
            ("unknown", unknown + " Any ideas about the change?"),
            ("probe_known", known + " What could help us tell why?"),
            ("probe_unknown", unknown + " What could help us tell why?"),
            ("probe_hint_known", known + " What could help us tell why?"),
            ("probe_hint_unknown", unknown + " What could help us tell why?"),
            ("pivot", "I'll leave that mystery alone. My poem won first prize!"),
            ("probe_hint_pivot", "I'll leave that mystery alone. My poem won first prize!"),
        ):
            case = topic + "_" + mode
            db = ChatDatabase(root / (case + ".db"))
            with closing(db._get_conn()), local_transport(), patch.multiple(
                    hunch, GUESS=guess, QUALITY=quality):
                db.add_message(case, "user", note)
                db.add_message(case, "assistant", "Oh, that's interesting.")
                current = db.add_message(case, "user", turn)
                assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                assembler.set_user_display_name_provider(lambda: "Mira")
                host = hunch.HunchReplay(db, block)
                host._chat_db = db
                host.session_key = case
                probe = block
                assembler.set_inner_life_providers(
                    question_balance=host._render_question_balance_block,
                    concept_hypothesis=(lambda _, b=probe: b) if mode.startswith("probe")
                    else host._render_concept_hypothesis_block)
                messages, meta = assembler.assemble_with_budget(
                    case, turn, current_user_message_id=current,
                    context_window=8192, response_budget=150)
                offered = block in meta.system_prompt
                if "hint" in mode:
                    # Contrast only the last instruction. Keep the candidate and
                    # ordinary handling in the same position in both arms.
                    messages[0] = {**messages[0], "content": messages[0]["content"] + "\n" + HINT}
                structured = bool(os.getenv("AIKO_CHECK_DRAFT") and "hint" in mode)
                if structured:
                    messages[-1] = {**messages[-1], "content": turn + (
                        '\n[Return {"open":"one difference still unknown or pass",'
                        '"reply":"suggest one direct measurement across occasions, '
                        'or follow the new story if they moved on"}.]')}
                reply = "".join(client.chat_stream(
                    messages, model=args.model, think=False, surface="hunch_replay",
                    format_json=structured,
                    options=dict(seed=args.seed, num_ctx=8192, num_predict=150, temperature=0.3)))
                print(json.dumps(dict(case=case, seed=args.seed, offered=offered, turn=turn,
                                      structured=structured, reply=reply,
                                      finish=client.last_usage.done_reason)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
