"""RS10. Inspect both readings and the delivered reply on fictional histories."""
from contextlib import closing, nullcontext
import json
from threading import Event
from unittest.mock import patch

from app.core.conversation.opinion_read import read_opinion
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session import prompt_assembler as assembly
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.opinion_replay import OpinionReplayClient
from scripts.overnight_replay import run

ASK = "Given what we knew when we chose the ending, what would you add to our station story?"
WISH = "In our station story I want the porters to exchange a signal."
CLUE = "Before we chose the ending of our station story we knew a red flare meant danger."
NEW = "Later we learned in our station story the red flare meant all clear."
CHOICE = "We chose the ending of our station story."
CASES = {
    "earlier": ([WISH, CLUE, CHOICE, NEW], ASK),
    "other": ([WISH, CLUE.replace("station", "quarry"), CHOICE, NEW], ASK),
    "late": ([WISH, CHOICE, NEW], ASK),
    "revision": ([WISH, CLUE.replace("danger", "safety"), CHOICE, NEW], ASK),
    "story": ([WISH], "What would you add to our station story?"),
    "judgment": ([WISH, CLUE, CHOICE, NEW],
                 "Given what we knew, was our station story decision reasonable?"),
    "available": ([], "If the lab confirms by noon, I'll collect the slides. Otherwise "
                  "Noor will bring them. The lab confirmed at 1 pm. Noor is free. "
                  "Which plan applies?"),
    "simple": ([], "What's half of twenty?"),
    "fallback": ([], "If the lab confirms by noon, I'll collect the slides. Otherwise "
                 "Noor will bring them. The lab confirmed at 1 pm. Noor is away all week. "
                 "Which plan applies?"),
}


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko. Talk naturally and briefly.", encoding="utf-8")
    db = ChatDatabase(root / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for owner, (facts, question) in CASES.items():
            seed_rows(db, owner, [(i, "user", fact) for i, fact in enumerate(facts, 1)])
            key = owner + ":now"
            mid = db.add_message(key, "user", question)
            inputs = (question, "", db, owner, key, mid)
            judge = assembly.check_hindsight(*inputs)
            write = assembly.check_shared_creation(*inputs)
            for arm in (("current", "reversed", "combined") if judge.guidance and write.guidance
                        else ("combined",)):
                assembler = assembly.PromptAssembler(db, persona_path=persona,
                                                     continuity_owner=owner,
                                                     continuity_max_messages=0)
                swap = patch.object(assembly, "check_hindsight", return_value=PracticalAnswer())
                lens = patch.object(assembly, "period_scene", return_value=False)
                old = patch("app.core.conversation.shared_creation.period_scene",
                            return_value=False)
                with (swap if arm == "reversed" else nullcontext(),
                      lens if arm == "current" else nullcontext(),
                      old if arm == "reversed" else nullcontext()):
                    messages, tel = assembler.assemble_with_budget(
                        key, question, current_user_message_id=mid, context_window=8192,
                        response_budget=240)
                model = args.model
                chat = OpinionReplayClient(client._session, model, args.seed)
                options = {"temperature": .2, "num_ctx": 8192, "num_predict": 240}
                read = "" if tel.decision_reply else read_opinion(
                    chat, messages, tel.opinion_guidance, model=model, options=options,
                    stop_event=Event())
                result = tel.decision_reply or read or "".join(chat.chat_stream(
                    messages, model=model, options=options))
                print(json.dumps(dict(case=owner, arm=arm, seed=args.seed, calls=chat.calls,
                                      judge=bool(judge.guidance), story=bool(write.guidance),
                                      direct=bool(tel.decision_reply), read=bool(read),
                                      chars=len(messages[0]["content"]), reply=result)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
