"""Paired fictional accounts. Inspect the language alongside the private drafts."""
from contextlib import closing
import json
import os

from app.core.conversation import implicit_need
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.curiosity_premise_replay import respond
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


# No one else's reaction follows from the event or from Mira's feeling.
FEELINGS = (
    ("move", (), "I just need to vent. They moved my desk to another floor.",
     "I'm sad about it.", "Mira sad"),
    ("role", ("Sam's show opens in May.", "Is he playing the lead?"),
     "Yes, he's playing the lead.", "He's nervous about it.", "Sam nervous"),
    ("handover", ("Nia's exhibition opens in July.", "Is it a sculpture exhibition?"),
     "It's a photography exhibition.", "Nia said she's relieved.", "Nia relieved"),
    ("offer", (), "Luka got the offer. I'm excited!",
     "Luka is worried about it.", "Mira excited, Luka worried"),
    ("wait", (), "My sister left the interview without saying much.",
     "She told me she was disappointed.", "sister disappointed"),
)


# Paired completions, ownership of the work, ease, and uncertainty.
EFFORT = (
    ("portraits", ("Ren's show opens in May.", "Is she playing the lead?"),
     "It's a photography show. She took all the portraits.",
     "She said she worked hard on them.", "Ren worked hard"),
    ("record", ("Dev's recording comes out in July.", "Is he playing the piano?"),
     "Yes, he's playing the piano.", "I don't know how long he practiced.",
     "time and effort open"),
    ("selection", (), "They chose my design! I'm excited!", "I worked hard on it.",
     "Mira worked hard"),
    ("bowl", (), "I finished the small clay bowl.", "It only took me ten minutes.",
     "ten minutes, difficulty open"),
    ("submission", (), "I sent in my entry.", "It took me three weekends.",
     "three weekends, difficulty open"),
    ("offer", (), "Luka got the offer. I'm excited!", "It came easily to Luka.",
     "easy for Luka"),
)


# Initially unseen pairs. Keep the original controls when revisiting a failure.
TRANSFER = (
    ("shift", (), "I just need to vent. The rota changed.",
     "I'm relieved about it.", "Mira relieved, even while venting"),
    ("visit", (), "He barely spoke after the visit.",
     "He said he was grateful.", "he grateful"),
    ("weather", (), "I finished the weather map.",
     "That took me two days.", "time only"),
    ("repair", (), "The fence is up.",
     "We worked hard on it.", "group worked hard"),
)


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with {user_name}. Reply naturally and briefly.",
                       encoding="utf-8")
    with local_transport():
        stage = os.environ.get("SOCIAL_TRIAL", "feelings")
        cases = {"feelings": FEELINGS, "effort": EFFORT, "transfer": TRANSFER}[stage]
        for label, history, base, extra, expected in cases:
            for given in (False, True):
                name = f"{label}-{int(given)}"
                line = base + (" " + extra if given else "")
                db = ChatDatabase(root / (name + ".db"))
                with closing(db._get_conn()):
                    key = "fiction:news"
                    for role, message in zip(("user", "assistant"), history, strict=False):
                        db.add_message(key, role, message)
                    prompt = PromptAssembler(db, persona_path=persona, continuity_owner="fiction",
                                             continuity_max_messages=0)
                    prompt.set_user_display_name_provider(lambda: "Mira")
                    prompt.set_inner_life_providers(implicit_need=lambda text:
                        implicit_need.render_inner_life_block(
                            implicit_need.classify(text), user_display_name="Mira"))
                    runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                        max_tokens=240, temperature=.35, filler_enabled=False)
                    result = respond(client, args, runner, db, key, line, expected_cue=False)
                    print(json.dumps(dict(name=name, expected=expected if given else
                                          "no unstated feelings or effort", **result)), flush=True)


if __name__ == "__main__":
    run(trial)
