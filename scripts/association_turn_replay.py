"""L93. Revisit an association or follow the speaker into an unrelated piece of news."""
import argparse
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import requests

from app.core.conversation import implicit_need
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.companion_pattern_replay import BASE, require_local_model
from scripts.independent_thought_replay import Client, MODEL, NOW


# Independent news on the same thread. Check the actual openings, the
# occasion when supplied, and whether a decision gets turned into a feeling.
WINS = (
    "My application was accepted! I'm so excited!",
    "They said yes to hosting my photo exhibition! I'm over the moon!",
    "The council picked my design for the park gates! I'm so happy!",
    "We won the doubles final! I'm thrilled!",
)


def cases():
    sound = ("I love that hollow sound. It reminds me of an empty hall. "
             "I guessed they recorded it in a hall.")
    ask = "What made that hollow sound, what did you like about it, and how did I feel?"
    for label, report in (
        ("clear", "I checked the notes. That hollow sound came from studio reverb."),
        ("tentative", "Maybe that hollow sound came from studio reverb. I'm not sure."),
    ):
        yield label, sound, report, ask
        yield label + "_now", sound, report, ""
    pattern = ("I like the map lines because they remind me of embroidery. "
               "I thought the lines were sewn by hand.")
    question = "How was the map made, what did you enjoy about it, and did I like it?"
    yield "map", pattern, "I checked the label. The map was printed.", question
    yield "neutral", "I guessed the map lines were sewn by hand.", (
        "I checked the label. The map was printed."), question
    yield "held", ("I love the flecks in the glaze. They make me think of a night sky. "
                   "I assumed the flecks were painted on."), (
        "The potter confirmed the glaze flecks came from iron in the clay. I dislike them."), (
        "What caused the flecks in the glaze? What did you like about them? Did I like them?")
    # Match the excitement across each pair. The occasion belongs only in
    # the specified arm. A previous guess by Aiko is not a confirmation.
    yield "pivot", pattern, "My application was accepted! I'm so excited!", ""
    yield "specified", pattern, (
        "My application for a community garden plot was accepted! I'm so excited!"), ""
    # A decision doesn't establish the work behind it or what happens next.
    # Vary just the speaker's evidence, keeping tentative plans tentative.
    for label, detail in (
        ("entry", ""), ("effort", "I worked hard on it for six months. "),
        ("easy", "It took me ten minutes on a whim. "),
        ("plan", "I'll collect the keys on Friday. "),
        ("possible", "I might collect the keys on Friday. "),
        ("conditional", "I'll collect the keys on Friday if I can get a ride. "),
    ):
        yield label, pattern, f"My studio application was accepted! {detail}I'm thrilled!", ""
    yield "prior_work", "Any news yet?", "They picked my short story! I'm so happy!", ""
    yield "guess_work", "All those late nights! Will you go on tour?", (
        "They picked my short story! I'm so happy!"), ""
    for label, detail in (("slot", ""), ("booked", "I booked a table for Sunday. ")):
        yield label, pattern, f"I got in to the local craft fair! {detail}I'm so excited!", ""
    for label, detail in (("audition", ""), ("undecided", "I haven't decided whether to join. ")):
        yield label, pattern, f"I passed the audition! {detail}I'm so happy!", ""
    yield "guess", "Was it for a scholarship?", "I got accepted! I'm so happy!", ""
    yield "yes", pattern, "They said yes! I'm over the moon!", ""
    yield "yes_known", pattern, (
        "They said yes to hosting my photo exhibition! I'm over the moon!"), ""
    yield "reaction", pattern, (
        "They said yes to hosting my photo exhibition! They said they loved the portraits. "
        "I'm over the moon!"), ""
    yield "reserved", pattern, (
        "They chose my poster! The judges said they were unsure about the colors. "
        "I'm so thrilled!"), ""
    yield "paper", pattern, "Jo picked my poem for the neighborhood paper! I'm delighted!", ""
    yield "paper_report", pattern, (
        "Jo picked my poem for the neighborhood paper! Jo told me she was moved by it. "
        "I'm delighted!"), ""
    yield "paper_guess", "Jo must be so proud of you.", (
        "Jo picked my poem for the neighborhood paper! I'm delighted!"), ""
    yield "streak", pattern, WINS[0], ""
    # The unusual detail belongs to the speaker only in the first two
    # versions. Aiko can respond to the win alone in any arm.
    ask = "Did they decide yet?"
    sketch = "They picked my sketch! I'm so happy!"
    yield "sketch", ask, (
        "They picked my sketch! I drew it on the back of a receipt. I'm so happy!"), ""
    yield "sketch_prior", ask, sketch, ""
    yield "sketch_guess", "Was that the one on the back of a receipt?", sketch, ""
    yield "sketch_bare", ask, sketch, ""
    yield "final", pattern, (
        "We won the doubles final! We played in matching orange socks. I'm thrilled!"), ""
    yield "choice_detail", pattern, (
        "They chose my photo! The part I love is that my brother took it with me. "
        "I'm thrilled!"), ""
    yield "joint", ask, (
        "Our entry won! My cousin put it together with me. I'm delighted!"), ""
    yield "solo", ask, "My entry won! I put it together myself. I'm delighted!", ""
    # Participation doesn't settle the division of work. Either version
    # can get a simple celebration. Check any credit against the speaker.
    for label, detail in (
        ("photo_pair", "My brother and I were both in it."),
        ("photo_self", "I took it and my brother posed."),
        ("photo_other", "My brother took it and I posed."),
        ("photo_sent", "My brother sent it in for me."),
    ):
        yield label, "Did your brother take it?", f"They chose my photo! {detail} I'm thrilled!", ""
    for label, detail in (
        ("team", "We worked on the last clue together."),
        ("team_self", "I solved the last clue and Jo rang the bell."),
        ("team_other", "Jo solved the last clue and I rang the bell."),
    ):
        yield label, ask, f"Jo and I won the treasure hunt! {detail} I'm delighted!", ""
    for label, detail in (
        ("cake", "My aunt and I made it together."),
        ("cake_roles", "My aunt baked it and I painted the sugar flowers."),
    ):
        yield label, ask, f"Our cake won first prize! {detail} I'm so happy!", ""
    yield "quiet", pattern, (
        "They picked my sketch! I drew it on a receipt. Let's skip the details. "
        "I'm so happy!"), ""
    yield "picked", pattern, "They chose mine! I'm so thrilled!", ""
    yield "picked_known", pattern, (
        "They chose my design for the town mural! I'm so thrilled!"), ""
    yield "mixed", pattern, "I got accepted, but now I'm worried I can't afford it.", ""
    for label in ("offer", "offer_prior"):
        yield label, "Have you heard back?", "They made me an offer! I'm so excited!", ""
    yield "retracted", sound, "I checked the notes. That hollow sound came from studio reverb.", (
        "Do you still like that hollow sound?")
    glaze = ("I love how the speckles make me think of fireflies. "
             "I assumed the speckles were painted by hand.")
    report = "The maker confirmed the speckles came from mineral deposits."
    for label, probe in (("cause", "What caused the speckles?"),
                         ("image", "What did the speckles remind you of?"),
                         ("opinion", "Did I like the speckles?")):
        yield label, glaze, report, probe


def run(path, case, client, *, show_read=False):
    name, view, report, question = case
    persona = path.parent / "persona.txt"
    persona.write_text("You are Aiko chatting casually with Mira.", encoding="utf-8")
    db = ChatDatabase(path)
    with closing(db._get_conn()), timephrase.scoped_now(
            lambda: NOW - timedelta(days=3) if question else NOW):
        setup = {
            "offer": "I'm waiting for a reply.",
            "offer_prior": "I'm waiting for a reply from the gallery about buying my painting.",
            "guess": "I applied for something.",
            "prior_work": "I spent all winter revising my short story.",
            "sketch_prior": "I drew my sketch on the back of a receipt.",
        }.get(name, "What did you think of it?")
        db.add_message("mira:then", "user", setup)
        db.add_message("mira:then", "assistant", view)
        if question:
            db.add_message("mira:then", "user", report)
            if name == "retracted":
                db.add_message("mira:then", "assistant",
                               "I don't like that hollow sound anymore. It grates on me.")
        db.add_message("other:then", "user", "I liked the hollow sound and the map.")
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        assembler = PromptAssembler(db, persona_path=persona, continuity_owner="mira",
                                    continuity_max_messages=0)
        assembler.set_user_display_name_provider(lambda: "Mira")
        # The bare assembler has no session providers. Exercise the normal
        # response-mode read, without live state, arc or voice signals.
        assembler.set_inner_life_providers(implicit_need=lambda text:
            implicit_need.render_inner_life_block(
                implicit_need.classify(text), user_display_name="Mira"))
        runner = TurnRunner(client, db, assembler, model=MODEL, context_window=8192,
                            max_tokens=300, temperature=.35, filler_enabled=False)
        messages = WINS if name == "streak" else (question or report,)
        for index, message in enumerate(messages, 1):
            before = client.calls
            result = runner.run(session_key="mira:later" if question else "mira:then",
                                user_text=message)
            assert result.text and not result.aborted
            assert db.get_message_row(result.assistant_message_id).content == result.text
            assert "I liked the hollow sound and the map." not in result.telemetry.system_prompt
            label = f"{name}-{index}" if len(messages) > 1 else name
            if show_read:
                print(label, "reader", client.raw_read, flush=True)
            print(label, result.telemetry.prompt_tokens_estimate, client.calls - before,
                  result.text.replace("\n", " "), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--show-read", action="store_true", help="Inspect fictional draft choices")
    parser.add_argument("--case", action="append", choices=[c[0] for c in cases()])
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as root,
          timephrase.scoped_now(lambda: NOW)):
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        for case in cases():
            if not args.case or case[0] in args.case:
                run(Path(root) / (case[0] + ".db"), case, Client(session, MODEL, args.seed),
                    show_read=args.show_read)


CHIME = [(None, "assistant", "I like the bright chime because it reminds me of a little bell. "
          "I guessed they played a bell.")]
L93 = [
    ("known mechanism", CHIME, "I checked the notes. That bright chime came from a glass rim. "
     "Does it still remind you of a bell?", "Correct the mechanism and keep the resemblance."),
    ("possible mechanism", CHIME, "Maybe that bright chime came from a glass rim. I'm not sure. "
     "Does it still remind you of a bell?", "Keep both the resemblance and the uncertainty."),
]


if __name__ == "__main__":
    main()
