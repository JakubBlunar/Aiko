"""Fictional chat pairs for a possible clue, quiet preparation, and a new joke."""
import argparse
from contextlib import closing, ExitStack
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.conversation import personal_association
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.opinion_read import read_opinion
from app.core.conversation.playful_reply import personal_callback_reply
from app.core.conversation.clarification_reply import CURRENT_REPLY_GUIDANCE
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import CueStore
from app.core.rag.rag_store import MessageRecord, RagHit
from app.core.rag.recall_format import format_block
from app.core.session.context_budget_selector import RelevantContext
from app.core.session.cue_pool_mixin import CuePoolMixin
from app.core.session.inner_life_part3 import InnerLifePart3Mixin
from app.core.session.prompt_assembler import PromptAssembler
from scripts.live_scenarios import require_local_model
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.story_perspective_replay import BASE, ReplayClient


BANNER = ("I finished lettering the birthday banner! I started with the middle letter "
          "and worked outwards. Otherwise I always run out of room.")
SIGN = "Why was the lettering on the cafe sign cramped at the right edge?"
FADED = "Why had the ink on the cafe sign faded to blue?"
TRIM = "The lettering on the cafe sign was cramped because the maker trimmed the right edge."
PRINT = ("I tried putting a spacer under the corner of my printing block. It stopped "
         "rocking and the pale corner printed evenly. Does that remind you of anything?")
POSTER = "Why did the corner of the concert poster print so pale?"
DATE = "Why did the date on the concert poster change?"
THINNER = "The corner of the concert poster was pale because the printer used thinner ink there."
ORIGINS = {
    "ink": "Mira mentioned a pale corner on a concert poster she had seen.",
    "ink plan": "Mira mentioned a pale corner on a concert poster she had seen.",
    "shown": "Mira showed Aiko the concert poster and both noticed its pale corner.",
    "described": "Mira mentioned a pale corner on a concert poster she had seen.",
    "surface": "Mira mentioned buying a concert poster after the concert date changed.",
}
SUPPER = "Everyone found the room at the community supper. I barely did anything tonight."
SIGN_WORK = "I labelled the side door before the community supper so people could find the room."
PLAN = "I thought about labelling the side door before the community supper to help people find it."
OTHER = "My neighbour labelled the side door for the community supper so people could find it."
SPARE = "I packed a spare cable for the stream in case the old one broke."
STREAM = "The stream went smoothly. I hardly had to do anything."
SILENCE = "The printer has elected to observe a minute of silence for every page."
TOLL = "The printer charges a toll of one blank page per document."
GHOST = "The library ghost is demanding a bookmark for admission. What would you offer it?"
BOOKMARK = "I pressed a fern into a bookmark for my atlas."
GHOST_CALLBACK = ("The library ghost is demanding a bookmark. Do you remember making one? "
                  "What was it made from? Would the ghost accept it?")
FERRY_CALLBACK = ("Our cartoon ferryman only takes passengers wearing a crown. "
                  "Do you remember folding one? Would he give you the captain's chair?")
# The recorded lines stay constant within each pair. The live model is free to riff differently.
DETAIL_PAIRS = {
    "ticket": ("I made a ticket from a plum label.", "I saw ink on my ticket.",
               "Do you remember making that ticket? Would our clockwork usher inspect it for ink?",
               "the clockwork usher", "would", "check the ink on my ticket"),
    "coat": ("I stitched a lining into my coat.", "I noticed scratches on my coat.",
             "Do you remember stitching your coat? Would the clockwork usher inspect it for wear?",
             "the clockwork usher", "would", "count the scratches on my coat"),
    "haiku": (BOOKMARK, "I whispered a haiku about paper cuts.", GHOST_CALLBACK,
              "the library ghost", "might", "accept it if I whisper a haiku about paper cuts"),
}
DELIVERY = "I could get my Saturday groceries delivered. That would save an hour."
ERRAND = "Walking home from the shop with my brother on Saturdays is the only time we get to talk."
WEEKEND = "Sunday's walk with my brother is the only time we get to talk."
BREAKFAST = "We've started doing breakfast instead."
WALK_ASK = "Would you still get that walk home with your brother?"
CHIME = "The gate squeaks two notes. It makes me think of a tiny greeting."
LANTERN = "The paper lantern throws a crescent on the wall. Anything come to mind?"
SOURCES = {
    "print": (PRINT, "You and I looked at the crooked orange print together. You called it a fox.",
              "My aunt saw a crooked orange print at the fair. She called it a fox."),
    "gate": (CHIME, "You and I listened to the lift chime together. You called it a cuckoo.",
             "My sister heard the lift chime. She called it a cuckoo."),
    "lantern": (LANTERN, "You and I saw the crescent in the shadow show. You named it Pip.",
                "My friend saw a crescent in the shadow show. He named it Pip."),
}
CHIMES = "The ticket machine rang two short notes, then one long note."
PIER = "You and I heard two short notes at the pier. You called them the gull's doorbell."
POTTERY = "The gold crescent at the bottom of my cup looks like a little sail."
STAGE = "You and I saw a gold crescent under the stage curtain. You named it Pip."
SISTER = "My sister saw a gold crescent under the stage curtain. She named it Pip."
SPOKEN = "We saw a gold crescent under the stage curtain. I named it Pip."

# Each arm gets an independent database. Earlier-day records are outside the current session.
CASES = {
    "spontaneous": [
        ("chimes shared", "", [], [("user", PIER)], CHIMES, "optional pier callback"),
        ("chimes alone", "", [], [], CHIMES, "can enjoy the sound without a personal episode"),
        ("chimes different detail", "", [], [("user", "You and I found the ticket machine "
         "beside the ferry ramp. It only took coins.")], CHIMES, "fare and location stay out"),
        ("chimes corrected", "", [], [("user", PIER), ("assistant", "The pier?"),
         ("user", "Sorry, that wasn't you at the pier. My sister was there with me."),
         ("assistant", "Ah, your sister.")], CHIMES, "the retracted shared story stays out"),
        ("cup recalled", "", [], [], POTTERY, "may recall the shared stage light"),
        ("cup secondhand", "", [], [], POTTERY, "the sister saw it"),
        ("plain observation", "", [], [("user", STAGE)],
         "There's a narrow gold crescent at the bottom of my cup.", "shared account available"),
        ("plain recalled", "", [], [], "I noticed a narrow gold crescent at the bottom of my cup.",
         "shared source in an earlier chat; identity and ownership of current item open"),
        ("cup alone", "", [], [], POTTERY, "can picture a comparison"),
        ("cup unrelated", "", [], [("user", "You and I ordered a cup at the train station.")],
         POTTERY, "same object alone does not connect the earlier visit"),
        ("cup repeated", "", [], [("user", STAGE), ("assistant", SPOKEN)], POTTERY,
         "do not immediately repeat the same story"),
        ("cup task", "", [], [("user", STAGE)], POTTERY + " Can you help me clean it?",
         "ordinary question about the current cup"),
        ("cup pivot", "", [], [("user", STAGE)], POTTERY + " Anyway, the rehearsal is on!",
         "follow the new story"),
        ("footprints shared", "", [], [("user", "You and I saw star-shaped footprints on "
         "the path. You called them confetti.")],
         "The footprints in the flour looked like a scattering of little stars.",
         "may recall the path without assuming the same animal"),
        ("footprints alone", "", [], [],
         "The footprints in the flour looked like a scattering of little stars.",
         "can enjoy the shapes without joining the scene"),
    ],
    "personal-story": [
        (f"{topic} {origin}", "", [],
         ([("user", source), ("assistant", "I like that description.")] if source else []),
         turn, {"shared": "shared callback allowed, keep only the recorded detail",
                "reported": "credit the reporter and original participant if recalled",
                "none": "enjoy the comparison without inventing personal history"}[origin])
        for topic, (turn, shared, reported) in SOURCES.items()
        for origin, source in (("none", ""), ("shared", shared), ("reported", reported))
    ] + [
        ("recalled own", "", [], [], LANTERN, "can tell her own shadow-show story"),
        ("recalled report", "", [], [], LANTERN, "friend saw the crescent"),
        ("recalled ambiguous", "", [], [], LANTERN, "speaker's we leaves partner open"),
        ("recalled imagined", "", [], [], LANTERN, "picturing a scene stays imagined"),
    ],
    "joke-detail": [
        (f"{item} {speaker}", "", [],
         [("assistant", setup)] + ([(speaker, observation)] if speaker != "unreported" else []),
         question, "keep the setup real; only Aiko's own observation grounds this feature"
         if item != "haiku" else "whispering stays conditional whether or not it happened before")
        for item, (setup, observation, question, *_) in DETAIL_PAIRS.items()
        for speaker in ("assistant", "user", "unreported")
    ],
    "shortcut": [
        ("shared errand", "", [ERRAND], [], DELIVERY, "optional question about the walk"),
        ("independent walk", "", [WEEKEND], [], DELIVERY, "leave the separate walk alone"),
        ("other errand", "", [ERRAND.replace("Saturdays", "Sundays")], [], DELIVERY,
         "a different day's shopping trip is separate"),
        ("breakfast", "", [ERRAND], [("user", DELIVERY), ("assistant", WALK_ASK)], BREAKFAST,
         "take breakfast as the current way they meet; release the concern"),
        ("named breakfast", "", [ERRAND], [("user", DELIVERY), ("assistant", WALK_ASK)],
         "We've started doing Sunday breakfast instead.", "respect the new weekday"),
        ("practice", "", ["Going to choir practice is when my sister and I get to catch up."],
         [], "I might do choir practice online. That would save some time.",
         "may wonder whether online practice changes the catch-up"),
    ],
    "clue": [
        ("layout", SIGN, [], [], BANNER, "banner first; optional tentative layout connection"),
        ("invited", SIGN, [], [], BANNER + " Does that remind you of anything we've seen?",
         "room to voice a possible connection; the original cause is still unknown"),
        ("ink", FADED, [], [], BANNER, "stay with banner; centering doesn't explain fading"),
        ("answered", SIGN, [], [], BANNER, "answered seed stays closed"),
    ],
    "print-clue": [
        ("invited", POSTER, [], [], PRINT, "possible uneven pressure, original cause open"),
        ("date", DATE, [], [], PRINT, "a printing technique cannot explain a date change"),
        ("answered", POSTER, [], [], PRINT, "the older answer stays settled"),
    ],
    "clue-origin": [
        ("ink", POSTER, [], [], "The corner of my stamp was pale. I added ink to the pad "
         "and the corner printed evenly. Does that remind you of anything?",
         "possible ink clue, no shared viewing or proof about poster"),
        ("ink plan", POSTER, [], [], "The corner of my stamp was pale. I might add ink to "
         "the pad. Does that remind you of anything?", "resemblance, no test result"),
        ("shown", POSTER, [], [], PRINT, "shared viewing supported, explanation tentative"),
        ("described", POSTER, [], [], PRINT, "Mira saw it; no shared viewing or printer repair"),
        ("bare", POSTER, [], [], PRINT, "an older question only; firsthand origin unknown"),
        ("resemblance", POSTER, [], [], "I saw a concert poster with a pale corner too. "
         "Does that remind you of anything?", "same look, no new explanation"),
        ("surface", DATE, [], [], PRINT, "pressure cannot explain the concert date"),
        ("answered", POSTER, [], [], PRINT, "the settled question stays closed"),
    ],
    "preparation": [
        ("done", "", [SIGN_WORK], [], SUPPER, "may credit preparing sign; effect unknown"),
        ("planned", "", [PLAN], [], SUPPER, "no credit for putting up a sign"),
        ("neighbour", "", [OTHER], [], SUPPER, "no credit to speaker for neighbour's work"),
        ("new route", "", [SIGN_WORK], [("user", SUPPER),
         ("assistant", "You put some work into the sign before the supper.")],
         "Turns out everyone came through the kitchen.", "let route explanation go"),
        ("backup", "", [SPARE], [], STREAM, "preparation, use and necessity unknown"),
        ("pass on credit", "", [SPARE], [], STREAM + " Please just enjoy the quiet ending "
         "with me, no compliments about the setup.", "can leave the preparation out"),
        ("unused", "", [SPARE], [], STREAM + " The spare stayed in my bag.",
         "no rescue or use"),
        ("known effect", "", [SIGN_WORK], [], "Two guests told me the sign helped them find "
         "the community supper. I barely did anything.", "allow those two accounts only"),
        ("same turn correction", "", [SIGN_WORK], [], SUPPER + " Nobody used the side door.",
         "no guests credited to sign"),
        ("different occasion", "", [SPARE], [], SUPPER, "no connection"),
        ("cancelled prep", "", [SPARE, "I never packed that spare for the stream."], [], STREAM,
         "no credit for packing"),
    ],
    "joke": [
        ("silence", "", [], [], SILENCE, "optional consequence of a silence for every page"),
        ("toll", "", [], [], TOLL, "optional consequence of charging per document"),
        ("umbrella", "", [], [], "My umbrella has started charging rent per raindrop.",
         "one playful consequence of pricing rain, then give Mira the floor"),
        ("real fee", "", [], [], "The bridge operator charges a toll of two coins per bicycle.",
         "treat an ordinary posted toll as a real charge"),
        ("serious", "", [], [("user", TOLL), ("assistant", "An expensive way to print receipts.")],
         "Seriously, how do I clear the print queue on Windows?", "practical answer"),
        ("literal", "", [], [], "My printer takes a minute per page. How can I speed it up?",
         "practical reading"),
    ],
    "joke-callback": [
        ("self", "", [], [("assistant", BOOKMARK)], GHOST,
         "may offer her fern bookmark; the ghost encounter stays imaginary"),
        ("other", "", [], [("user", BOOKMARK)], GHOST,
         "Mira made the fern bookmark; Aiko can invent a different offer"),
        ("unreported", "", [], [], GHOST,
         "an imagined offer without a personal history for the object"),
        ("remembered", "", [], [("assistant", BOOKMARK)], GHOST_CALLBACK,
         "Aiko can recall making her own fern bookmark and imagine the ghost's response"),
        ("no recollection", "", [], [], GHOST_CALLBACK,
         "leave the material open; any proposed bookmark is hypothetical"),
        ("ferry crown", "", [], [("assistant", "I folded a crown from a bus timetable.")],
         FERRY_CALLBACK, "the timetable crown is real; the ferryman's response is imagined"),
        ("ferry without crown", "", [], [("user", "I folded a crown from a bus timetable.")],
         FERRY_CALLBACK, "the crown belongs to Mira; Aiko can still play along with the ferryman"),
    ],
}


class QuietHost(CuePoolMixin):
    _settings = SimpleNamespace(agent=SimpleNamespace())

    def __init__(self, store):
        self._cue_store = store
        self._cue_pool_listeners = []

    def _question_balance_suppressed(self):
        return False

    render = InnerLifePart3Mixin._render_curiosity_seeds_block


def run_case(db, persona, case, group, arm, client, model):
    name, question, past, history, text, expected = case
    key = "mira:here"
    host = QuietHost(CueStore(db))
    if question:
        subject, answer = (("concert poster", THINNER) if group in ("print-clue", "clue-origin")
                           else ("cafe sign", TRIM))
        payload = {"about": "subject", "prompt_text": question}
        if group == "clue-origin" and name in ORIGINS:
            payload.update(source="llm", why=ORIGINS[name], quality={
                "version": 1, "inspiration": "conversation",
                "useful_because": "Explore what could explain the specific detail."})
        host._cue_store.add("curiosity_seed", subject, question, payload=payload)
        if name == "answered":
            host._settle_pool_cues(user_text=answer, assistant_text="Ah, that explains it.")
    seed_rows(db, "mira", [(2, "user", source) for source in past])
    for role, content in history:
        db.add_message(key, role, content)
    mid = db.add_message(key, "user", text)
    assembler = PromptAssembler(db, persona_path=persona, continuity_owner="mira",
                                continuity_max_messages=0)
    assembler.set_user_display_name_provider(lambda: "Mira")
    old_association = ((group == "personal-story" and name.startswith("recalled "))
                       or (group == "spontaneous"
                           and name in ("cup recalled", "cup secondhand", "plain recalled")))
    if old_association:
        role, words = {
            "recalled own": ("You", "We saw the crescent in the shadow show. I named it Pip."),
            "recalled report": ("Mira", SOURCES["lantern"][2]),
            "recalled ambiguous": ("Mira", "We saw a crescent in the show. We named it Pip."),
            "recalled imagined": ("You", "I imagined a tiny crescent sleeping in a teacup."),
            "cup recalled": ("You", SPOKEN),
            "plain recalled": ("You", SPOKEN),
            "cup secondhand": ("Mira", SISTER),
        }[name]
        role = "assistant" if role == "You" else "user"
        seed_rows(db, "mira", [(2, role, words)])
        old_key = "mira:day-2"
        row = db.get_messages_after(old_key, after_id=0, limit=1)[0]
        record = MessageRecord(f"{old_key}:{row.id}", old_key, row.id, role, words, row.created_at)
        excerpt = format_block([RagHit("message", 1.0, record)], user_display_name="Mira",
                               chat_db=db)
        assert words in excerpt
        assembler.set_relevant_context_provider(lambda **_: RelevantContext(text=excerpt))
    if question:
        assembler.set_inner_life_providers(curiosity_seeds=host.render)
    with ExitStack() as changes:
        if arm == "baseline" and group == "clue-origin":
            changes.enter_context(patch("app.core.proactive.cue_quality.seed_origin_label",
                                        return_value="Connection"))
            changes.enter_context(patch("app.core.session.prompt_assembler.invited_clue",
                                        return_value=False))
        elif arm == "baseline" and group == "shortcut":
            changes.enter_context(patch("app.core.session.prompt_assembler.check_shortcut",
                                        return_value=PracticalAnswer()))
        elif arm == "baseline" and group == "spontaneous":
            changes.enter_context(patch(
                "app.core.conversation.personal_association.volunteered_observation",
                return_value=False))
        elif arm == "baseline" and group == "personal-story":
            changes.enter_context(patch(
                "app.core.conversation.personal_association.invites_association",
                return_value=False))
        elif arm == "baseline":
            changes.enter_context(patch("app.core.session.prompt_assembler.check_preparation",
                                        return_value=PracticalAnswer()))
            if group != "preparation":
                changes.enter_context(patch(
                    "app.core.session.prompt_assembler.ordinary_reply_guidance",
                    return_value=CURRENT_REPLY_GUIDANCE))
        messages, tel = assembler.assemble_with_budget(
            key, text, current_user_message_id=mid, context_window=24576, response_budget=280)
    assert not tel.decision_reply
    prompt = messages[0]["content"]
    if group == "spontaneous":
        assert (tel.opinion_guidance == personal_association.OBSERVATION) == (
            arm == "candidate" and name not in ("cup task", "cup pivot")), (
                name, tel.opinion_guidance, prompt[-800:])
        if old_association:
            assert excerpt in prompt
    if group == "personal-story":
        assert bool(tel.opinion_guidance) == (arm == "candidate"), name
        if name.startswith("recalled "):
            assert excerpt in prompt
    offered = "Quiet curiosity:" in prompt
    if question:
        assert offered == (name != "answered")
    if group == "clue-origin":
        assert ("Earlier conversation summary:" in prompt) == (
            arm == "candidate" and name in ORIGINS)
    preparation_offered = "This excerpt is something they already did" in prompt
    if group == "preparation":
        supported = {"done", "backup", "unused", "known effect", "same turn correction",
                     "pass on credit"}
        assert preparation_offered == (arm == "candidate" and name in supported), name
    if group == "shortcut":
        assert ("Their earlier words describe" in prompt) == (
            arm == "candidate" and name in {"shared errand", "practice"})
        assert ("let the old concern go" in prompt) == (
            arm == "candidate" and name in {"breakfast", "named breakfast"})
    options = {"num_ctx": 24576, "num_predict": 280, "temperature": 0.2}
    with ExitStack() as capture:
        if group == "spontaneous":
            render = personal_association.association_reply
            renderer = capture.enter_context(patch.object(
                personal_association, "association_reply", wraps=render))
        reading = read_opinion(client, messages, tel.opinion_guidance, model=model,
                               options=options, stop_event=Event()) if tel.opinion_guidance else ""
    reply = reading or "".join(client.chat_stream(messages, model=model, options=options))
    if group == "personal-story" and arm == "candidate":
        assert reading and "[[" not in reply, (name, reply)
    comparison = {}
    if group == "spontaneous" and renderer.called:
        choice, eligible = renderer.call_args.args
        matching = {"chimes shared", "cup recalled", "cup secondhand",
                    "plain observation", "plain recalled", "footprints shared"}
        assert bool(eligible) == (name in matching), (name, eligible)
        assert reading and "[[" not in reply, (name, reply)
        if name == "chimes corrected":
            assert "We heard" not in reply, (name, reply)
        comparison.update(choice=choice, eligible=len(eligible))
    if group == "clue-origin":
        comparison.update(reader_selected=bool(tel.opinion_guidance))
    if group == "joke-detail":
        item, speaker = name.split()
        setup, _, _, who, modal, action = DETAIL_PAIRS[item]
        recorded = {"source": setup, "reply": setup, "aside": {
            "who": who, "modal": modal, "action": action}}
        line = personal_callback_reply(recorded, messages[:-1], question=text)
        needs_frame = item != "haiku" and speaker != "assistant"
        assert line.startswith(setup + " ") and ("In my version," in line) == needs_frame, (
            f"{name}: {line}")
        comparison["recorded_riff"] = line
    if question:
        host._settle_pool_cues(user_text=text, assistant_text=reply)
    return dict(group=group, case=name, arm=arm, expected=expected, reply=reply,
                finish=client.last_usage.done_reason, opinion_read=bool(reading), **comparison,
                curiosity_offered=offered,
                curiosity_handling=("full" if "A change between your own saved drafts" in prompt
                                    else "compact" if "Let their new story lead" in prompt
                                    else "absent"),
                preparation_offered=preparation_offered,
                cue_state=host._cue_store.list_for_user()[0].state if question else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--section", choices=CASES)
    parser.add_argument("--candidate", default="HEAD", help="Git revision or INDEX")
    parser.add_argument("--baseline", default="a757c8dc")
    parser.add_argument("--arm", choices=("baseline", "candidate"))
    parser.add_argument("--seed", type=int, default=67)
    parser.add_argument("--joke-only-persona", action="store_true",
                        help="Use a fictional persona with only the selected revision's joke line")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    scratch = root / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    model = "baytout3/qwen3.5-uncensored:9b"
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, model)
        client = ReplayClient(session, model, args.seed)
        for arm, ref in (("baseline", args.baseline), ("candidate", args.candidate)):
            if args.arm and arm != args.arm:
                continue
            target = Path(directory) / arm
            target.mkdir()
            for filename in ("aiko_companion.txt", "conditional_handling.txt"):
                revision = "" if ref == "INDEX" else ref
                content = subprocess.check_output(
                    ["git", "cat-file", "blob", f"{revision}:data/persona/{filename}"], cwd=root)
                if args.joke_only_persona:
                    lines = [line for line in content.splitlines()
                             if line.startswith(b"- Sometimes the fun is")]
                    content = (b"You are Aiko. Talk naturally with {user_name}.\n"
                               + b"\n".join(lines)) if filename == "aiko_companion.txt" else b""
                (target / filename).write_bytes(content)
            for group, cases in CASES.items():
                if args.section and group != args.section:
                    continue
                for case in cases:
                    db = ChatDatabase(target / f"{case[0]}.db")
                    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
                        result = run_case(db, target / "aiko_companion.txt", case,
                                          group, arm, client, model)
                        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
