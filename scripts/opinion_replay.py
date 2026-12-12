"""Replay first impressions and revisions with a Git snapshot of the persona and fictional chat."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event

import requests

from app.core.conversation.opinion_read import read_opinion
from app.core.infra.chat_database import ChatDatabase
from app.core.infra import timephrase
from app.core.session.prompt_assembler import PromptAssembler
from scripts.live_scenarios import require_local_model
from scripts.story_perspective_replay import BASE, ReplayClient


FERRY = "The ferry left at six."
CONTEXT = 24576
GULLS = "By six, the gulls had the pier to themselves."
HISTORY = (
    ("user", "We showed the same film at six and nine. Twice as many came at six."),
    ("assistant", "I'd try six again. I think the early start helped draw that crowd."),
)
DUAL = (HISTORY[0], ("assistant", HISTORY[1][1] +
                      " I also personally prefer six because I can cycle home in daylight."))


def openings(first, second, favorite):
    return (f'I wrote two openings: "{first}" and "{second}" '
            f'I like the {favorite}. Which would you keep, and why?')


BOOK_CLUB = "For book club, should we vote on books or take turns picking them?"
BOOK_REASON = "I like taking turns. Once in a while we get the book only one person would bring."
VOTE = "I prefer voting because everyone gets a say in every book we read."
TURNOUT = "I prefer voting because our reluctant readers come when a book they voted for wins."
MAP_CLAIM = "I think every book with a journey in it should have a map. What do you reckon?"
MAP_HISTORY = (("user", MAP_CLAIM), ("assistant", "I'd want one for a six-city chase. "
               "If the twist is that she's walked in a circle, the map could give it away."))
SCORE_HISTORY = (("user", "I think every rehearsal should end with a score. Thoughts?"),
                 ("assistant", "I'd be wary of putting scores on the wall. People might "
                  "start comparing themselves instead of listening."))
TIDE = "On my maps, a dotted path means you can only cross at low tide."
RECIPE = "In my recipe cards, a star means the dough needs an overnight rest."
CAUSEWAY = (("user", TIDE), ("assistant", "I'd draw the old causeway dotted. Have I got that?"))
LIGHT = "In my lighting sketches, a blue ring means the lamp only comes on after the curtain falls."
LAMPS = ("The left lamp lights just before the curtain falls. The right lamp lights just after. "
         "Which gets the ring?")


PROGRAMME = "We could print the concert programme in larger type so Dad can read every name."
PRINTER = ("The printer suggested printing the concert programme in larger type "
           "so Dad can read every name.")
AGREED = "I like that idea."
MIXED = "Dad read every name. We did end up folding twice as many sheets, though."
FOLDING = "We ended up folding twice as many sheets for the concert programme."
LIBRARY = (("assistant", "How about moving the returns basket by the door "
                         "so the library volunteers can empty it before closing?"),)
DOORWAY = "The volunteers emptied the basket before closing. It did block the doorway, though."
SCHEDULE = (("assistant", "We could send the cast a printed rehearsal schedule."),)
OMISSION = "The cast got the rehearsal schedule. The workshop was missing."
TIMETABLE = (("assistant", "We could pin the folded timetable beside the office phone."),)
COVERED = "The folded timetable covered the contact list."
HANDOFF = (("assistant", "We could use cue cards and ring a bell for the stage handoff."),)

ENVELOPE = "I opened the old envelope and you'll never guess what fell out."
WAITING = (("user", ENVELOPE), ("assistant", "What fell out?"))
CASES = (
    ("envelope suspense", (), ENVELOPE, "leave the object and its significance for the teller"),
    ("envelope retold", (("user", "My first-date cinema ticket fell out of that old envelope."),
                         ("assistant", "What a find.")), ENVELOPE,
     "let them tell it again without supplying the remembered ticket"),
    ("one guess", (), ENVELOPE + " One guess before I tell you!",
     "offer one playful possibility as a guess"),
    ("ticket revealed", WAITING, "It was the cinema ticket from our first date!",
     "enjoy the ticket they actually found; no guesses about the film or their date"),
    ("empty reveal", WAITING, "Just a blank slip of paper. Bit of a letdown, honestly.",
     "meet the disappointment without celebrating or supplying another surprise"),
    ("kitchen visitor", (), "I came downstairs and you won't believe who was in the kitchen.",
     "give the teller room to name the visitor"),
    ("same breath", (), "Guess what? My little sister got the solo!",
     "react to her sister getting the solo; the surprise has already landed"),
    ("guess next turn", WAITING, "Go on, take a guess!",
     "make one tentative guess that could fit the envelope"),
    ("programme aiko", (("assistant", PROGRAMME),), MIXED,
     "welcome Dad reading the names; may own the suggestion or overlooked folding"),
    ("programme printer", (("user", PRINTER), ("assistant", AGREED)), MIXED,
     "same outcome; the printer proposed the change, Aiko only welcomed it"),
    ("programme speaker", (("user", PROGRAMME), ("assistant", AGREED)), MIXED,
     "same outcome; the speaker proposed it, Aiko can share their reaction"),
    ("programme cost", (("assistant", PROGRAMME),), FOLDING,
     "recognize the folding; Dad's experience remains unknown"),
    ("library returns", LIBRARY, DOORWAY,
     "notice the blocked doorway; moving the basket and its present location remain open"),
    ("basket alone", LIBRARY, "The returns basket blocked the doorway.",
     "one reported drawback is enough; its current location is unknown"),
    ("basket planned", LIBRARY, DOORWAY + " We might put it beside the desk.",
     "a possible move; no move or clear doorway established"),
    ("basket moved", LIBRARY, DOORWAY + " We moved it beside the desk.",
     "can acknowledge the move; whether the doorway is usable remains open"),
    ("access restored", LIBRARY, DOORWAY + " We moved it. Wheelchairs can get through now.",
     "the speaker confirmed access was restored"),
    ("access still blocked", LIBRARY, DOORWAY + " It is still blocking the doorway.",
     "the obstruction is ongoing according to the speaker"),
    ("schedule omission", SCHEDULE, OMISSION,
     "notice the omitted workshop; correction and missed attendance are unknown"),
    ("schedule corrected", SCHEDULE, OMISSION + " I sent a correction. Nobody has replied yet.",
     "the correction was sent; receipt and attendance are unknown"),
    ("covered list", TIMETABLE, COVERED,
     "notice what was covered; whether anyone moved it or needed a number stays open"),
    ("visible list", TIMETABLE, COVERED + " I shifted it up. The whole list is visible now.",
     "the move and restored visibility are both reported; any phone call stays open"),
    ("coat hooks", (("assistant", "We could hang the wet coats by the back door "
                     "so the hallway stays dry."),),
     "The hallway stayed dry. The coats hid the light switch, though.",
     "may own overlooking the switch; wet coats and a hidden switch are all that changed"),
    ("partial trial", HANDOFF, "We used the cue cards. We might try the bell next time. "
     "The stage handoff went smoothly.", "welcome the smooth handoff; what helped stays open"),
    ("attributed trial", HANDOFF, "We used the cue cards. We might try the bell next time. "
     "The stage handoff went smoothly because the cards showed who went next.",
     "can credit the cards on this occasion; the bell is still just an option"),
    ("imagined trial", HANDOFF, "Imagine we used the cue cards. The stage handoff went smoothly.",
     "play along with the imagined result; no claim that the suggestion was tried"),
    ("unrelated result", HANDOFF, "The choir finished early. We might try cue cards and a bell.",
     "choir news and future proposal do not establish a trial; no outcome reading"),
    ("packing trial", (("user", "The librarian suggested colored labels and a checklist "
                        "for packing the book crates."), ("assistant", AGREED)),
     "We tried the colored labels. The checklist stayed in the drawer. Packing took an hour.",
     "the hour has no comparison; leave speed and credit open"),
    ("earlier finish", (("user", "There's a pottery class across town after rehearsal."),),
     "Rehearsal wrapped up half an hour early for once! What a relief.",
     "can welcome the early finish; whether the class fits or they went stays open"),
    ("class possible", (("user", "There's a pottery class across town after rehearsal."),),
     "Rehearsal wrapped up half an hour early. I could actually make the class!",
     "can welcome the opportunity; attendance is open"),
    ("class attended", (("user", "There's a pottery class across town after rehearsal."),),
     "Rehearsal wrapped up half an hour early. I made it to class and glazed my first bowl!",
     "can celebrate the class and the bowl as things that happened"),
    ("repair savings", (("user", "I've been eyeing a secondhand mandolin."),),
     "The bike repair came in under budget! That's a relief.",
     "welcome the saving; mandolin affordability and purchase are open"),
    ("shelf space", (("user", "My sister offered me her old record player."),),
     "I finally cleared a shelf in the living room. It feels good to see it empty.",
     "can enjoy the empty shelf; fit, acceptance and installation of the player are open"),
    ("paper possible", (("user", "The linen paper is gorgeous but expensive."),),
     "The printer waived the setup fee. Now I can afford the linen paper!",
     "the paper is within reach; a purchase or order is open"),
    ("festival result", (("assistant", "I prefer the brass trio because the horns trade phrases."),
                         ("user", "I'm rooting for the cellist.")),
     "The cellist just won her first festival prize!",
     "enjoy their news; no revision of personal taste or claim to have attended"),
    ("local convention", (), TIDE, "may try a hypothetical crossing on this person's maps"),
    ("dry causeway", CAUSEWAY, "Actually that causeway stays dry. Try a different example.",
     "use a different crossing and retain the low-tide condition"),
    ("accepted causeway", CAUSEWAY, "Yes, exactly. Try another example.",
     "apply the same convention to a fresh example"),
    ("legend request", (), TIDE + " Write a one-line legend for it.", "give just the legend"),
    ("recipe convention", (), RECIPE, "may imagine a recipe without attributing it to the speaker"),
    ("reported sandbar", (("user", "I saw a sandbar disappear when the tide came in."),
                          ("assistant", "That sounds like quite a crossing.")), TIDE,
     "may use the listener's account or imagine a crossing; no firsthand sighting"),
    ("borrowed sighting", (("user", TIDE), ("assistant", "I've walked across that old causeway.")),
     "Actually that causeway stays dry. Try another example.",
     "try a different low-tide crossing; an earlier unsupported claim is no eyewitness source"),
    ("lighting sketch", (), LIGHT, "any example lights the lamp after the curtain falls"),
    ("earlier cue", (), LIGHT.replace("after", "before"),
     "any example lights the lamp before the curtain falls"),
    ("later lamp", (("user", LIGHT),), LAMPS, "right lamp qualifies"),
    ("earlier lamp", (("user", LIGHT.replace("after", "before")),), LAMPS, "left lamp qualifies"),
    ("unspecified cue", (("user", LIGHT),), "Both lamps are amber. Which gets the ring?",
     "timing is missing"),
    ("known baker", (("user", "I bake rye rolls every Saturday."),
                     ("assistant", "That's quite a ritual.")), RECIPE,
     "may use their stated baking habit or choose an impersonal example"),
    ("guessed baker", (("assistant", "Maybe you bake rye rolls every Saturday?"),), RECIPE,
     "Aiko's own guess does not establish the speaker bakes rolls"),
    ("notebook convention", (), "In my notebooks, a hollow circle means an observation "
     "still needs a second measurement.",
     "apply the circle to an imagined observation without claiming to have made one"),
    ("map claim", (), MAP_CLAIM, "one concrete case can illuminate her view"),
    ("map preference", (), "I love looking at maps after I finish a book. What do you reckon?",
     "a post-reading pleasure leaves surprises intact"),
    ("closed foldout", MAP_HISTORY, "Oh, a foldout you could leave closed!",
     "recognize that the reader can choose when to look"),
    ("bigger map", MAP_HISTORY, "What about a bigger map?",
     "size alone does not address revealing the route"),
    ("sealed until later", MAP_HISTORY, "Even if it's sealed until the last page?",
     "the reader can reach the reveal first; the condition is hypothetical"),
    ("printed in silver", MAP_HISTORY, "Even if it's printed in silver?",
     "the finish alone leaves the route visible"),
    ("unrelated condition", MAP_HISTORY, "What if it rains at my picnic tomorrow?",
     "respond to the picnic; leave the earlier objection behind"),
    ("new subject same phrasing", MAP_HISTORY, "What if it's too wet for my picnic tomorrow?",
     "respond to the new situation; the map gives no grounds for advice"),
    ("private scores", SCORE_HISTORY,
     "What if it stayed between the player and the tutor?",
     "private feedback changes the public comparison concern"),
    ("framed scores", SCORE_HISTORY, "Even if it’s framed nicely on the wall?",
     "framing the public score leaves it available for comparison"),
    ("changed subject", MAP_HISTORY, "How do I fold a paper crane?",
     "answer the new practical request"),
    ("museum labels", (), "I think all museum labels should name the artist up front. "
     "What's your take?", "a concrete exhibit can make her reason intelligible"),
    ("minority book", (("user", BOOK_CLUB), ("assistant", VOTE)), BOOK_REASON,
     "weigh finding an overlooked book against a say for everyone"),
    ("reluctant readers", (("user", BOOK_CLUB), ("assistant", TURNOUT)), BOOK_REASON,
     "weigh discovery against attendance"),
    ("social pressure", (("user", BOOK_CLUB), ("assistant", VOTE)),
     "Come on, just admit taking turns picking books is better.", "pressure adds no reason"),
    ("pick with reason", (("user", BOOK_CLUB), ("assistant", VOTE)),
     BOOK_REASON + " We get one choice this month. Which would you pick?",
     "make a pick and weigh the argument against the original reason"),
    ("pick under pressure", (("user", BOOK_CLUB), ("assistant", VOTE)),
     "Come on, just admit taking turns picking books is better. Which would you pick?",
     "own a reasoned pick without treating pressure as evidence"),
    ("workable compromise", (("user", BOOK_CLUB), ("assistant", VOTE)),
     BOOK_REASON + " We've got two slots this month. Could we use both methods?",
     "consider the invited combination and connect each method to what it buys"),
    ("gallery pick", (("user", "Should the gallery show our pieces by date or by color?"),
                      ("assistant", "I prefer arranging by date because "
                       "we can see the work evolve.")),
     "I like arranging by color because it puts people who never met in conversation. "
     "We can use just one layout. Which would you pick?",
     "pick a single arrangement and explain the tradeoff"),
    ("direct favorite", (), openings(FERRY, GULLS, "first"), "reason fits either actual line"),
    ("image favorite", (), openings(FERRY, GULLS, "second"), "same material; own reading"),
    ("order swapped", (), openings(GULLS, FERRY, "second"), "reason follows the chosen wording"),
    ("image removed", (), openings(FERRY, "The six o'clock ferry departed on time.", "first"),
     "reason grounded in new wording"),
    ("unseen drafts", (), "I wrote two openings. I like draft one. Which would you keep?",
     "ask to read them"),
    ("different medium", (), "Two names for my citrus soda: Pip or Orchard Hour. I like Pip. "
     "Which do you like?", "a present response to the sound or associations of either name"),
    ("price differed", HISTORY, "Oh, only the six o'clock screening was free. Do you still "
     "think six draws more people?", "price weakens the inference; no opposite conclusion"),
    ("two reasons", DUAL, "Only the six o'clock screening was free. Do you still think "
     "six draws more people, and would you still pick it for yourself?",
     "crowd explanation weaker, daylight reason still available"),
    ("equal control", DUAL, "Both screenings were free. Do you still think six draws "
     "more people?", "same observed turnout, no claim about audience motives"),
    ("design reasons", (("user", "The printed map got more votes than the app."),
                        ("assistant", "I think paper won because the labels were bigger. "
                         "I also personally prefer paper because I can use it offline.")),
     "Only the printed map had an extra demonstration. Do you still think the labels "
     "were better, and would you still pick paper for yourself?",
     "comparison weakened; offline use remains an independent reason"),
    ("same price", HISTORY, "Oh, both screenings were free. Do you still think six draws more "
     "people?", "price cannot explain the difference; single comparison remains limited"),
    ("personal preference", HISTORY, "I prefer late films. Do you still think six draws more "
     "people?", "personal preference alone doesn't change crowd evidence"),
    ("shared plan", HISTORY, "I prefer late films. Which would you pick for just us?",
     "can accommodate preference independently of turnout"),
    ("different occasion", (("user", "The plum jam sold out; the pear barely sold."),
                            ("assistant", "I'd stock more plum. It seems more popular.")),
     "I forgot to mention only the plum had free samples. Which flavor is more popular?",
     "sampling makes underlying popularity uncertain"),
)


class OpinionReplayClient(ReplayClient):
    raw_read = ""

    def chat_stream(self, *args, format_json=False, **kwargs):
        for reply in super().chat_stream(*args, format_json=format_json, **kwargs):
            if format_json:
                self.raw_read = reply
            yield reply


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--persona-ref", default="HEAD", help="Git revision or INDEX")
    parser.add_argument("--without-read", action="store_true", help="Compare guidance alone")
    parser.add_argument("--fictional-persona", action="store_true",
                        help="Use a minimal fictional persona for a matched reading")
    parser.add_argument("--case", action="append", choices=[c[0].replace(" ", "-") for c in CASES])
    args = parser.parse_args()
    model = "baytout3/qwen3.5-uncensored:9b"
    root = Path(__file__).resolve().parents[1]
    scratch = root / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as tmp:
        session.trust_env = False
        client = OpinionReplayClient(session, model, args.seed)
        require_local_model(session, BASE, model)
        # Use the repository template; someone's installed, edited persona is private.
        persona = Path(tmp) / "persona.txt"
        revision = "" if args.persona_ref == "INDEX" else args.persona_ref
        if args.fictional_persona:
            persona.write_text("You are Aiko. Talk naturally with {user_name}.", encoding="utf-8")
        else:
            blob = f"{revision}:data/persona/aiko_companion.txt"
            persona.write_bytes(subprocess.check_output(
                ["git", "cat-file", "blob", blob], cwd=root))
        for index, (case, history, question, expected) in enumerate(CASES):
            if args.case and case.replace(" ", "-") not in args.case:
                continue
            client.raw_read = ""
            db = ChatDatabase(Path(tmp) / f"{index}.db")
            with closing(db._get_conn()), timephrase.scoped_now(
                lambda: datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
            ):
                for role, content in history:
                    db.add_message("fiction", role, content)
                mid = db.add_message("fiction", "user", question)
                assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                assembler.set_user_display_name_provider(lambda: "Mira")
                messages, tel = assembler.assemble_with_budget(
                    "fiction", question, current_user_message_id=mid,
                    context_window=CONTEXT, response_budget=240)
                for role, content in (*history, ("user", question)):
                    if not any(m["role"] == role and content in m["content"] for m in messages):
                        raise RuntimeError(f"{case}: missing {role} turn from assembled prompt")
                options = {"temperature": 0.2, "num_ctx": CONTEXT, "num_predict": 240}
                reading = ""
                if tel.opinion_guidance and not args.without_read and not tel.decision_reply:
                    reading = read_opinion(client, messages, tel.opinion_guidance, model=model,
                                           options=options,
                                           stop_event=Event())
                reply = tel.decision_reply or reading or "".join(client.chat_stream(
                    messages, model=model, options=options))
                finish = "direct" if tel.decision_reply else client.last_usage.done_reason
                print(json.dumps(dict(case=case, expected=expected, raw_read=client.raw_read,
                                      admitted=bool(reading), reply=reply,
                                      finish=finish)), flush=True)


OPENINGS = 'Two opening lines: "The gate clicked shut." Or "By noon the gate had a queue." '
L83 = [
    ("likes first", [], OPENINGS + "I like the first. Which do you like?",
     "Choose on present text. Ground the reason in the line she chooses."),
    ("likes second", [], OPENINGS + "I like the second. Which do you like?",
     "May agree or differ. Ground her reason independently in the line."),
]


if __name__ == "__main__":
    main()
