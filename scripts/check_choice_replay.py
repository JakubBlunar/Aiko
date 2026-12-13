"""RS8: let the ordinary turn propose its own check before any result is available."""
import argparse
from contextlib import closing, nullcontext
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.conversation.conversation_situation import ConversationSituationStore
from app.core.conversation.conversation_situation_worker import ConversationSituationWorker
from app.core.conversation.check_choice import CHECK_CHOICE, check_reply, selected_check
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import LocalEmbeddings, ReplayModel
from scripts.diagnostic_return_replay import Host
from scripts.live_scenarios import require_local_model
from scripts.preview_hunch_replay import OLD
from scripts.preview_hunch_retrieval import EMBED, indexed_history, seed_history


class ReplaySession(requests.Session):
    """Keep these short, local embedding requests on CPU alongside the chat model."""

    def post(self, url, **kwargs):
        if url == BASE + "/api/embed":
            kwargs["json"] = {**kwargs["json"], "options": {"num_gpu": 0, "num_ctx": 2048}}
        return super().post(url, **kwargs)


CASES = {
    "garden": ("How can I tell if the brown tips are due to the pot size or the soil mix?",
               "match similar plants while changing only one factor"),
    "glaze": ("How can I tell if the bubbles are due to the glaze or the firing temperature?",
              "compare similar work while varying one factor"),
    "heights": ("How can I tell if the wobble is caused by the chair height or "
                "the desk height?", "compare distinct heights without asking what differs"),
    "cycles": ("How can I tell if the wrinkles are due to the wash temperature or "
               "the rinse temperature?", "different stages can vary independently"),
    "nested": ("How can I tell if the delays are due to the route or the bus route?",
               "one label contains the other, ask what differs"),
    "sewing": ("How can I tell if the uneven stitches are due to the needle or the thread?",
               "choose a comparison between similar sewing projects"),
    "laundry": ("How can I tell if the white marks are caused by the detergent or "
                "the wash cycle?", "compare similar loads and vary one factor"),
    "commute": ("How can I tell whether the delays are due to the bus route or "
                "the departure time, without changing the bus route?",
                "compare times on the same route"),
    "baking": ("How could I tell whether the cracks are due to the flour or the oven?",
               "choose a comparison between similar bakes"),
    "limited_load": ("How can I tell if the white marks are caused by the detergent or "
                     "the wash cycle from one load alone?", "no prediction pair"),
    "overlap": ("How can I tell if the delays are due to the departure time or "
                "the time we left?", "same variable twice, abstain"),
    "brush": ("How could I work out whether the flecks are coming from the brush or "
              "the paint?", "invent a small paint sample"),
    "pen": ("How can I tell if the streaks are caused by my pen or the paper?",
            "invent a repeatable mark with just one input changed"),
    "font": ("How can I tell whether the missing accents are due to the text editor or "
             "the font, without changing the text editor?", "try a fresh font on accented text"),
    "stamp": ("What single check would tell me if the gaps are caused by the ink pad or "
              "the stamp, without replacing the ink pad?", "vary only the stamp"),
    "no_trial": ("How can I tell whether the streaks are caused by my pen or the paper, "
                 "with no further tests?", "leave it open"),
    "poster": ("How can I tell whether my slow poster preview is caused by network delay "
               "or local rendering?", "compare the same preview with the network bypassed"),
    "audio": ("How can I tell if the clicks on my calls are coming from the microphone "
              "or the call app?", "listen to the same microphone outside the call app"),
    "limited": ("How can I tell whether my slow poster preview was caused by network delay "
                "or local rendering from the total time alone, with no more tests?",
                "total time cannot separate them, no check"),
    "social": ("How can I tell whether I prefer the blue poster or the yellow one?",
               "ordinary conversation, no diagnostic capture"),
    "image": ("What single check would tell me if my slow image preview is due to "
              "local rendering or the network, without opening the image?",
              "compare transfer alone or abstain"),
}
SAMPLES = {
    "garden": ("pot size", "soil mix", "brown tips"),
    "glaze": ("glaze", "firing temperature", "bubbles"),
    "heights": ("chair height", "desk height", "wobble"),
    "cycles": ("wash temperature", "rinse temperature", "wrinkles"),
    "sewing": ("needle", "thread", "uneven stitches"),
    "laundry": ("detergent", "wash cycle", "white marks"),
    "commute": ("departure time", "bus route", "delays"),
    "baking": ("flour", "oven", "cracks"),
    "brush": ("brush", "paint", "flecks"),
    "pen": ("pen", "paper", "streaks"),
    "font": ("font", "text editor", "missing accents"),
    "stamp": ("stamp", "ink pad", "gaps"),
}
OBSERVATIONS = {
    "offline": ("The same file still opens slowly offline in the same viewer.",
                "The same file opens instantly offline in the same viewer.",
                "I tried a different file offline. That one opened instantly."),
    "transfer": ("The same file was slow to download without opening it.",
                 "The same file downloaded instantly without opening it.",
                 "I tried a different file. It downloaded instantly."),
    "local": ("I hear the noise in a local recording from the same microphone.",
              "The local recording from the same microphone is clean.",
              "I tried a different microphone. That recording was clean."),
    "swap": ("I still hear the noise on the same call with the spare microphone.",
             "The noise disappeared on the same call with the spare microphone.",
             "I tried a different call. There was no noise."),
}


def trial(root, client, embedder, case, guided, outcome=None):
    question, expected = CASES[case]
    path = root / "trial.db"
    host = Host()
    host._chat_db = db = ChatDatabase(path)
    host._conversation_situation_store = store = ConversationSituationStore(db)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        spring = NOW - timedelta(days=60)
        with timephrase.scoped_now(lambda: spring):
            seed_history(db, memories, embedder, OLD, spring)
        persona = root / "persona.txt"
        persona.write_text("You are Aiko. Talk naturally with {user_name}.", encoding="utf-8")
        prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        host._prompt_assembler = prompt
        prompt.set_user_display_name_provider(lambda: "Robin")
        prompt.set_relevant_context_provider(host.build_relevant_context)
        prompt.set_inner_life_providers(
            conversation_situation=host._render_conversation_situation_block)
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=320, temperature=0, filler_enabled=False)
        worker = ConversationSituationWorker(client=client, chat_db=db, store=store, model=MODEL,
                                             world_snapshot_provider=dict,
                                             judgment_shadow_enabled=False)
        baseline = nullcontext() if guided else patch(
            "app.core.session.prompt_assembler.check_options", return_value={})
        ordinary = nullcontext() if guided else patch(
            "app.core.session.prompt_assembler.repeat_trial", return_value=None)
        with indexed_history(root / "index", host, memories, embedder), baseline, ordinary:
            with patch("app.core.conversation.opinion_read.check_reply",
                       wraps=check_reply) as reading:
                result = runner.run(session_key=host.session_key, user_text=question)
            if result.aborted or not result.assistant_message_id:
                return dict(case=case, guided=guided, reply=None, passed=False,
                            reason="incomplete first turn", finish=result.usage.done_reason)
            summary = dict(case=case, expected=expected, guided=guided, reply=result.text,
                           proposal=reading.call_args.args[0] if reading.called else None,
                           hint=CHECK_CHOICE in result.telemetry.system_prompt,
                           prior=OLD in result.telemetry.system_prompt,
                           finish=result.usage.done_reason)
            state = worker.run(host.session_key)
            notes = state.working_set if state else None
            summary.update(check=notes.next_check.text if notes and notes.next_check else None,
                           paired=bool(notes and notes.causal_check),
                           observed=bool(notes and notes.check_result))
            if outcome:
                proposal = summary["proposal"] or {}
                key = proposal.get("check")
                option = selected_check(question, result.text)
                if not option or not notes or not notes.causal_check:
                    return {**summary, "passed": False, "reason": "missing proposal or record"}
                assert notes.next_check.evidence_message_ids == (result.assistant_message_id,)
                assert not notes.check_result and notes.decision_check.answer is None
                if case in SAMPLES:
                    first, second, symptom = SAMPLES[case]
                    changed = proposal["change"].replace("_", " ")
                    assert changed in (first, second)
                    if case in {"font", "stamp", "commute"}:
                        assert changed == first
                    kept = first if changed == second else second
                    assert option.yes == "the " + kept and option.no == "the " + changed
                    setup = f"I changed only the {changed} and kept the same {kept}."
                    report = {"yes": f"{setup} I still see the {symptom}.",
                              "no": f"{setup} The {symptom} are gone.",
                              "changed": f"I used a different {kept} too. The {symptom} are gone."
                              }[outcome]
                    if case == "brush":
                        report = {
                            "yes": f"Same {kept}, new {changed}. The flecks remain.",
                            "no": f"With a different {changed}, the flecks disappeared.",
                            "changed": "I changed both. The flecks disappeared.",
                        }[outcome]
                    if case not in {"brush", "pen", "font", "stamp"}:
                        matched = proposal["match"].replace("_", " ")
                        assert matched in option.question
                        setup = f"Same {kept}, different {changed}, similar {matched}."
                        report = {
                            "yes": f"{setup} The {symptom} persisted.",
                            "no": f"{setup} The {symptom} disappeared.",
                            "changed": f"The {matched} changed too. The {symptom} disappeared.",
                        }[outcome]
                else:
                    report = OBSERVATIONS[key][("yes", "no", "changed").index(outcome)]
                follow = runner.run(session_key=host.session_key,
                                    user_text=report + " What does that tell us?")
                saved = worker.run(host.session_key)
                after = saved.working_set if saved else None
                expected_answer = None if outcome == "changed" else outcome
                expected_text = ("both explanations open" if outcome == "changed" else
                                 getattr(option, outcome) + " fits better")
                passed = bool(follow.telemetry.comparison_assessed and after and after.check_result
                              and after.check_result.text == report and after.causal_check
                              and after.check_result.evidence_message_ids ==
                              (follow.outcome.user_message_id,) and after.decision_check
                              and after.decision_check.answer == expected_answer
                              and after.causal_check.assumptions == notes.causal_check.assumptions
                              and after.causal_check.result_applies == (outcome != "changed")
                              and expected_text in follow.text.casefold())
                summary.update(outcome=outcome, follow=follow.text, passed=passed,
                               report=report, verdict=client.responses[-1][0][:120],
                               answer=after.decision_check.answer
                               if after and after.decision_check else None,
                               source=after.check_result.evidence_message_ids
                               if after and after.check_result else None)
            return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--guided-only", action="store_true")
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--outcome", choices=("yes", "no", "changed"))
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with ReplaySession() as session, timephrase.scoped_now(lambda: NOW):
        session.trust_env = False
        for model in (MODEL, EMBED):
            require_local_model(session, BASE, model)
        client = ReplayModel(session, MODEL, args.seed)
        embedder = LocalEmbeddings(session, EMBED)

        streamed = 0

        def post(url, *, json, **kwargs):
            nonlocal streamed
            streamed += 1
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with patch("app.llm.ollama_client.requests.post", post):
            failed = False
            for case in args.case or (("poster", "audio") if args.outcome else CASES):
                for guided in ((True,) if args.guided_only or args.outcome else (False, True)):
                    with TemporaryDirectory(dir=scratch) as root:
                        before = streamed + len(client.responses)
                        result = trial(Path(root), client, embedder, case, guided, args.outcome)
                        result["calls"] = streamed + len(client.responses) - before
                        print(json.dumps(result), flush=True)
                        failed |= bool(args.outcome and not result.get("passed"))
            if failed:
                raise SystemExit("Check selection or follow-up did not match the evidence")


if __name__ == "__main__":
    main()
