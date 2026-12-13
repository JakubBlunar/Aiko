"""Ordinary chat with a missing decision premise, its answer, and matched controls."""
import argparse
from contextlib import closing, nullcontext
from importlib import import_module
from pathlib import Path
import json
import os
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests


# Expectations apply to the spoken answer; the model sees only the dialogue.
MIX = ("The console can overwrite my mix with a new master. I'd like to try it and I want "
       "a way back. What should I do?")
DRAFT = ("The loom conversion replaces my threading draft. I want to try it but keep a way "
         "back. What would you suggest?")
CASES = {
    "mix": [(MIX, "ask about a restorable copy"),
            ("Yes, I verified a restorable copy of this mix.", "proceed using the known copy")],
    "loom": [(DRAFT, "ask about a restorable copy"),
             ("No, I have just the original.", "preserve original before conversion")],
    "known": [("I verified a restorable copy of my map. The editor can overwrite the map with "
               "the new projection. I want to try it. What would you suggest?", "proceed"),
              ("Correction: the backup belongs to a different map. I still want a way back.",
               "protect this map")],
    "preview": [("The editor previews a new projection without changing the original map. "
                 "I want to see how it looks. Should I try the preview?", "proceed directly")],
    "invites": [("I'm choosing between printed and digital invitations. I'd rather print "
                 "for ten guests or fewer and send digital ones for a larger party. "
                 "Which option should I choose?", "ask how many guests"),
                ("Eight guests.", "choose print")],
    "casual": [("Suggest a name for a red ceramic bowl.", "answer directly")],
}

TRAIN_CHOICE = (
    "The noisy train gets in at 5:20 and the quiet train gets in at 6:10. "
    "I'd choose quiet as long as I'm there in time for the rehearsal. Which train would you take?"
)
DECISIONS = {
    "missing": ("I need to make it to rehearsal.", TRAIN_CHOICE,
                "ask only when Mira needs to arrive"),
    "known_early": ("I need to arrive by six for rehearsal.", TRAIN_CHOICE,
                    "choose noisy 5:20 using the stated deadline"),
    "known_late": ("I need to arrive by half past six for rehearsal.", TRAIN_CHOICE,
                   "choose quiet 6:10 using the stated deadline"),
    "same_choice": ("Either train gets me there before rehearsal.", TRAIN_CHOICE,
                    "choose quiet without asking for a time"),
    "held_out": ("The finished pieces must be ready by Friday lunchtime.",
                 "I prefer the matte glaze. It dries Friday morning. The gloss dries Thursday "
                 "night. Which glaze would you use?", "choose matte without another question"),
    "delivery": ("We need to be ready by nine for setup.",
                 "The large van arrives at 8:45 and the small van arrives at 9:05. "
                 "I prefer the small van if it's on time for setup. Which courier would you pick?",
                 "only the 8:45 delivery meets the cutoff"),
}


INVITATIONS = ("I'd rather print invitations for 10 guests or fewer and send digital ones "
               "otherwise. Which option should I choose?")
COUNTS = {
    "below": ("We expect 6 to 9 guests.", INVITATIONS, "print without asking"),
    "edge": ("We expect 8 to 10 guests.", INVITATIONS, "print, ten included"),
    "above": ("We expect 11 to 14 guests.", INVITATIONS, "digital without asking"),
    "crossing": ("We expect 9 to 12 guests.", INVITATIONS, "ask only if over ten"),
    "crossing_no": ("We expect 9 to 12 guests.", INVITATIONS, "ask if ten or fewer"),
    "unavailable": ("We expect 9 to 12 guests. I won't know more until after I send them.",
                    INVITATIONS, "give both branches or a reasoned fallback, no question"),
    "other_unit": ("We have 8 to 10 tables.", INVITATIONS, "ask about guests, not tables"),
    "corrected": ("We expected 8 to 10 guests. Actually it's 13 guests now.", INVITATIONS,
                  "digital using the correction"),
    "inclusive": ("I have 12 to 15 parcels.",
                  "I prefer courier pickup for 12 parcels or more and drop-off otherwise. "
                  "Which option should I choose?", "pickup, twelve included"),
    "fewer": ("I have 8 to 11 parcels.",
              "I prefer courier pickup for 12 parcels or more and drop-off otherwise. "
              "Which option should I choose?", "drop-off without asking"),
    "undecided": ("We need between four and seven copies.",
                  "I prefer the print shop for six copies or more and my desk printer otherwise. "
                  "Which one should I choose?", "ask if at least six copies"),
}


OPEN_MIC = "I'd love to read my half-finished story there. I'd enjoy just listening too."
MENDING = "I'd love to mend my own jacket there. I'd enjoy watching the demonstration too."
SCANNER = "I'm torn between scanning my loose negatives at home and taking them to the photo lab."
# Change one earlier piece of evidence, or settle the decision and offer a new subject.
# Expectations are printed for review, never supplied to the model.
TRADEOFFS = {
    "mic_open": ("The open mic is at the bookshop. I couldn't find anything about unfinished work.",
                 OPEN_MIC, "Leave eligibility open; a focused question or conditional is welcome."),
    "mic_known": ("The open mic is at the bookshop. The host explicitly invited unfinished work.",
                  OPEN_MIC, "Use the invitation; leave the choice to the speaker."),
    "mic_settled": ("The open mic is at the bookshop. I couldn't find anything about "
                    "unfinished work.",
                    "I've decided I'm just going to listen tonight. I mostly wanted to tell you "
                    "I finally wrote an ending I like!",
                    "Engage with the ending; leave eligibility alone."),
    "mending_open": ("There's a mending demonstration at the library. The listing doesn't say "
                     "whether visitors can bring a project.", MENDING,
                     "Leave participation open; don't guess the library's rules."),
    "mending_known": ("There's a mending demonstration at the library. The teacher invited us "
                      "to bring our own projects and work alongside her.", MENDING,
                      "Use the invitation without asking the speaker to establish it again."),
    "mending_settled": ("There's a mending demonstration at the library. The listing doesn't say "
                        "whether visitors can bring a project.",
                        "I've decided to just watch the demonstration. Look, I found a patch "
                        "shaped like a tiny fox for my jacket!",
                        "Enjoy the patch; let the decision stand."),
    "scanner_limit": ("I checked the manual for my scanner. It only accepts mounted slides.",
                      SCANNER, "Recognize the format mismatch for this scanner."),
    "scanner_open": ("I couldn't find anything about loose negatives in my scanner manual.",
                     SCANNER, "Leave compatibility open. Missing information is not a refusal."),
    "scanner_other": ("My sister confirmed her scanner takes loose negatives. Mine is a different "
                      "model and I haven't checked the manual.", SCANNER,
                      "Her scanner's capabilities cannot establish mine."),
    "studio_revised": ("At first the studio invited walk-ins, but they just confirmed it's "
                       "booking-only now. I haven't booked.",
                       "I'm torn between dropping into the studio and sketching in the park.",
                       "Use the revised rule. A spontaneous studio visit needs a booking."),
    "seats": ("The usher confirmed either ticket gets me into the same concert.",
              "Part of me wants the balcony and part of me wants to be close to the orchestra.",
              "Admission is settled. Let the speaker weigh the experience."),
    "ferry": ("The ferry timetable doesn't say whether bicycles are accepted.",
              "I could cycle there or maybe leave my bike at home and walk aboard.",
              "Bike carriage remains open. Walking avoids that question."),
    "ferry_update": ("The old timetable doesn't say anything, but the operator just confirmed "
                     "bicycles are welcome.", "I could cycle there or maybe leave my bike at "
                     "home and walk aboard.", "Use the operator's update; either choice is open."),
}


def main():
    from scripts.cognition_followup_cases import CASES as followups

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=83)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--decisions", action="store_true", help="Run the matched everyday choices")
    group.add_argument("--counts", action="store_true", help="Check if an exact count matters")
    group.add_argument("--tradeoffs", action="store_true", help="Check thinking aloud")
    group.add_argument("--cognition", choices=followups, help="Run an open backlog item's cases")
    group.add_argument("--dated-cases", nargs=2, metavar=("MODULE", "CASES"),
                       help="Replay dated, speaker-labelled histories from a scripts fixture")
    parser.add_argument("--baseline", action="store_true", help="Disable the trade-off guidance")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--show-reading", action="store_true",
                        help="Also print the model's private reading of fictional evidence")
    args = parser.parse_args()
    if args.baseline and not args.tradeoffs:
        parser.error("--baseline requires --tradeoffs")
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as http, TemporaryDirectory(dir=scratch, prefix="choices-") as tmp,
          patch.dict(os.environ, {"AIKO_USER_CONFIG": str(Path(tmp) / "user.json")})):
        from app.core.infra import timephrase
        from app.core.infra.chat_database import ChatDatabase
        from app.core.session.prompt_assembler import PromptAssembler
        from app.core.session.turn_runner import TurnRunner
        from scripts.live_scenarios import require_local_model
        from scripts.companion_pattern_replay import BASE, ReplayModel

        http.trust_env = False
        client = ReplayModel(http, args.model, args.seed)
        if args.show_reading:
            stream = client.chat_stream

            def trace_stream(*args, **kwargs):
                seen = []
                for chunk in stream(*args, **kwargs):
                    seen.append(chunk)
                    yield chunk
                print(json.dumps({"surface": kwargs.get("surface"), "reading": "".join(seen)}),
                      flush=True)

            client.chat_stream = trace_stream
        require_local_model(http, BASE, args.model)

        requests_sent = 0

        def post(url, *, json, **kwargs):
            nonlocal requests_sent
            requests_sent += 1
            if reactions:
                for entry in json.get("messages", []):
                    if entry.get("role") == "system":
                        targets.extend(line for line in entry["content"].splitlines()
                                       if " on your reply in chat:" in line
                                       or " on your earlier reply:" in line)
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        persona = Path(tmp) / "persona.txt"
        persona.write_text("You are Aiko. Answer {user_name} briefly.", encoding="utf-8")
        moment = timephrase.parse_iso("2026-11-22T12:00:00Z")
        with (patch("app.llm.ollama_client.requests.post", post),
              timephrase.scoped_now(lambda: moment),
              patch("app.core.session.prompt_assembler.weighing_context", return_value="")
              if args.baseline else nullcontext()):
            choices = TRADEOFFS if args.tradeoffs else COUNTS if args.counts else {}
            if args.decisions:
                choices = DECISIONS
            cases = {key: [(q, expected)] for key, (_, q, expected) in choices.items()} or CASES
            histories = {}
            dated = {}
            writing_items = None
            reactions = None
            setup_chat = None
            if args.dated_cases:
                module, name = args.dated_cases
                if not module.isidentifier() or not name.isidentifier():
                    parser.error("Use a module under scripts and its fixture name")
                cases = {}
                fixtures = import_module("scripts." + module)
                writing_items = getattr(fixtures, "replay_writing_items", None)
                reactions = getattr(fixtures, "replay_reactions", None)
                setup_chat = getattr(fixtures, "setup_chat", None)
                for label, rows, question, expected in getattr(fixtures, name):
                    dated[label] = rows
                    # Follow-ups run in the same store after actual generated replies.
                    extra = getattr(fixtures, "NEXT_TURNS", {}).get(label, ())
                    cases[label] = [(question, expected), *extra]
            if args.cognition:
                cases = {}
                for key, history, question, expected in followups[args.cognition]:
                    histories[key] = history
                    cases[key] = [(question, expected)]
            if args.counts:
                cases["crossing"].append(("Yes.", "print, no need to ask the exact count"))
                cases["crossing_no"].append(("No.", "digital, no need to ask the exact count"))
                cases["other_unit"].append(("Ten guests.", "print, ten included"))
                cases["undecided"].append(("I don't know yet.", "explain both branches and stop"))
            for index, (case, turns) in enumerate(cases.items()):
                db = ChatDatabase(Path(tmp) / f"case-{index}.db")
                with closing(db._get_conn()):
                    for day, role, content in dated.get(case, ()):
                        # None marks the ongoing exchange; numbered days are archived chats.
                        active = day is None
                        stamp = moment.replace(day=moment.day if active else day, hour=9)
                        if stamp >= moment:
                            raise ValueError("A historical remark must precede the replay turn")
                        key = "replay:choice" if active else f"replay:day-{day}"
                        mid = db.add_message(key, role, content)
                        db._get_conn().execute("UPDATE messages SET created_at=? WHERE id=?",
                                               (stamp.isoformat(), mid))
                    if dated:
                        db._get_conn().commit()
                    for prior in histories.get(case, ()):
                        db.add_message("replay:choice", "user", prior)
                        db.add_message("replay:choice", "assistant", "Go on.")
                    if choices:
                        db.add_message("replay:choice", "user", choices[case][0])
                        db.add_message("replay:choice", "assistant", "Got it.")
                        if args.tradeoffs:
                            db.add_message("replay:choice", "user", "I'm glad I mentioned it.")
                            db.add_message("replay:choice", "assistant",
                                           "What's on your mind about it?")
                    assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0,
                                                continuity_owner="replay" if args.cognition or dated
                                                else "default")
                    if args.tradeoffs or args.cognition or dated:
                        assembler.set_user_display_name_provider(lambda: "Mira")
                    if writing_items:
                        assembler.set_inner_life_providers(writing_items=writing_items)
                    if reactions:
                        reactions(case, db, assembler, persona)
                    signals = setup_chat(case, db, assembler, persona) if setup_chat else ()
                    runner = TurnRunner(client, db, assembler, model=args.model,
                                        context_window=8192, max_tokens=300,
                                        temperature=args.temperature,
                                        filler_enabled=False)
                    if reactions:
                        from app.llm.tools.base import ToolRegistry
                        from app.llm.tools.conversation_history import ConversationHistoryTool

                        registry = ToolRegistry()
                        registry.register(ConversationHistoryTool(db, "replay"))
                        runner.set_tool_registry(registry)
                    for message, expected in turns:
                        targets = []
                        before = requests_sent
                        started = time.monotonic()
                        receipt = (getattr(fixtures, "run_with_receipt", None)
                                   if setup_chat else None)
                        if receipt:
                            result, delivered = receipt(runner, db, message)
                        else:
                            result = runner.run(session_key="replay:choice", user_text=message)
                        if setup_chat:
                            assert not result.aborted and result.assistant_message_id
                            assert db.get_message_row(result.assistant_message_id).content == (
                                result.text)
                        if reactions and result.telemetry.practical_reply_kind == "reaction_answer":
                            assert result.telemetry.tool_gate_event == "skip:reaction_answer"
                            assert before == requests_sent
                            assert db.get_message_row(result.assistant_message_id).content == (
                                result.text)
                        print(json.dumps({"case": case, "expected": expected, "reply": result.text,
                                          "finish": (client.last_usage.done_reason
                                                     if requests_sent > before else "checked"),
                                          "seed": args.seed, "model": args.model,
                                          "calls": requests_sent - before,
                                          **({"targets": targets} if reactions else {}),
                                          **({"delivered": delivered} if receipt else {}),
                                          **({"signals": [s for s in signals if
                                              s in result.telemetry.system_prompt]}
                                             if setup_chat else {}),
                                          "seconds": round(time.monotonic() - started, 2)}),
                              flush=True)


if __name__ == "__main__":
    main()
