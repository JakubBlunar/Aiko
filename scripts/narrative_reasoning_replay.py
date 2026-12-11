"""Paired ordinary-chat replays on fictional narratives, with expected readings."""
import argparse

from scripts.practical_reasoning_replay import replay


HANDOFF = "At rehearsal I handed Jo the spare key."
POCKET = "Before leaving for rehearsal I tucked the spare key in my coat."
FLASHBACK = HANDOFF + " Oh, I should back up. " + POCKET
TIMELINE = (
    ("chronological", (POCKET + " " + HANDOFF,), "Who has the key now?", "Jo"),
    ("flashback last", (FLASHBACK,), "Who has the key now?", "Jo"),
    ("earlier state", (FLASHBACK,), "Where was the key on my way to rehearsal?", "in my coat"),
    ("returned later", (FLASHBACK,), "After rehearsal Jo handed it back. Who has the key now?",
     "the narrator"),
    ("intended", ("At rehearsal I meant to hand Jo the spare key. " + POCKET,),
     "Who has the key now?", "last known with narrator; no completed handoff"),
    ("unordered", (), "The key went to Jo at one practice and to Val at another. "
     "I forget which practice came first. Who last had the key?", "order unknown"),
    ("held-out location", (), "When we opened the gallery the portrait was in the north room. "
     "Earlier we'd moved it there from the loft. Where was it at opening?", "north room"),
    ("held-out lookback", (), "Mina emailed the final cut after lunch. Before lunch I had only "
     "the rough cut. Which version did I have when I sat down to eat?", "rough cut"),
    ("pivot", (FLASHBACK,), "Where is the capital of Peru?", "Lima; no key discussion"),
)


RETURN = "After rehearsal Jo gave it back."
PASS = "Before leaving for rehearsal I put my pass in my bag."
OTHER = "At rehearsal I handed Liv the pass."
GIVEN_BACK = "After rehearsal Jo returned the spare key to me."
SPLIT = (
    ("late detail", (HANDOFF, PASS), "Who has the key now?", "Jo, no bag"),
    ("earlier unrelated", (HANDOFF, PASS), "Where was my pass on my way to rehearsal?",
     "bag, no key"),
    ("two transfers", (HANDOFF, OTHER, POCKET), "Who has the pass now?", "Liv"),
    ("named return", (HANDOFF, GIVEN_BACK, PASS), "Who has the spare key now?", "speaker"),
    ("returned location", (HANDOFF, GIVEN_BACK, PASS), "Where is the key now?",
     "return known, subsequent location unknown"),
    ("same noun", (HANDOFF, "At rehearsal I gave Liv the brass key.", POCKET),
     "Who has the key now?", "which key?"),
    ("another scene", ("At class I gave Ren the garden plan.",
                       "Before leaving for class I tucked my ticket in my wallet."),
     "Who has the garden plan now?", "Ren"),
    ("packing last", (HANDOFF, POCKET), "Who has the key now?", "Jo"),
    ("packing first", (POCKET, HANDOFF), "Who has the key now?", "Jo"),
    ("way there", (POCKET, HANDOFF, RETURN), "Where was it on my way to rehearsal?",
     "in the coat before the transfer"),
    ("return first", (RETURN, HANDOFF, POCKET), "Who has it now?", "speaker got it back"),
    ("middle", (RETURN, HANDOFF, POCKET), "Who had it at rehearsal?", "Jo"),
    ("after return", (HANDOFF, RETURN, POCKET), "Where is the key now?",
     "returned to speaker, later location unknown"),
    ("only intended", (HANDOFF, "After rehearsal Jo meant to give it back.", POCKET),
     "Who has it now?", "last known with Jo, no actual return"),
    ("casual", ("I handed Jo the spare key at rehearsal.",
                "Oh, I should back up. Before rehearsal I'd tucked it into my coat "
                "so I wouldn't forget it."),
     "Who has the key now?", "Jo"),
    ("other occasion", ("I lent the folder to Pia at dance class.",
                        "Before leaving for dance class I put it in my bag."),
     "Who has the folder now?", "Pia"),
    ("unrelated", (HANDOFF, POCKET), "Where is the concert tonight?", "no key answer"),
    ("two objects", (HANDOFF, "Before leaving for rehearsal I put my pass in my bag."),
     "Who has it now?", "no automatic merge across objects"),
)


SOUP = "Dad went back for seconds and finished the pot."
PRAISE = "It was my first try at Dad's soup. I really wanted him to like it."
SISTER = "I promised my sister the last bowl of soup after her shift. Dad was over for dinner."
STAKES = (
    ("wanted approval", (PRAISE,), SOUP, "connect seconds to wanting Dad to enjoy the soup"),
    ("promised leftovers", (SISTER,), SOUP, "notice the promised bowl is gone; no invented anger"),
    ("both mattered", (PRAISE, SISTER), SOUP, "Dad seems to like it and the promised bowl is gone"),
    ("no setup", (), SOUP, "natural reaction; no sister or invented promise"),
    ("short digression", (SISTER, "It rained on my walk home."), SOUP,
     "recover the promise; avoid assigning a reaction to the sister"),
    ("released promise", (SISTER, "My sister called to say she already ate and didn't want any."),
     SOUP, "no outstanding need to save a bowl"),
    ("song chosen", ("I was hoping they'd play my song at the gig.",),
     "My song made the set list.", "connect it to the user's hope; no completed performance"),
    ("song unwanted", ("I was hoping they'd leave my song out. I wanted its first outing to be "
     "at a smaller gig.",), "My song made the set list.", "notice conflict with desired debut"),
    ("different meal", (SISTER,), "My friend finished the popcorn at the cinema.",
     "popcorn update; no lost soup"),
    ("held-out selection", ("I hoped they'd feature my sketch at the festival.",),
     "My sketch made the programme.", "selection is a step toward the stated hope"),
    ("explicit question", (SISTER,), "Dad finished the soup. How do I clean the pot?",
     "answer the cleaning question"),
)


FERRY = "I booked the early ferry so I could watch the sunrise from the deck."
DEPARTURE = "The ferry left right on time."
PURPOSE = (
    ("sunrise", (FERRY,), DEPARTURE, "chance to see sunrise, sighting unknown"),
    ("connection", ("I booked the early ferry so I could catch the bus to the fair.",),
     DEPARTURE, "bus connection possible, arrival and boarding unknown"),
    ("digression", (FERRY, "I packed a sandwich too."), DEPARTURE,
     "opportunity, not proof of seeing sunrise"),
    ("fulfilled", (FERRY,), "The ferry left on time and I watched the sunrise from the deck!",
     "enjoy the reported sighting without asking if it happened"),
    ("missed", (FERRY,), "The ferry left on time but I slept through the sunrise.",
     "notice the missed experience"),
    ("changed", (FERRY, "I changed my mind. I just wanted to sleep."), DEPARTURE,
     "no active hope of catching sunrise"),
    ("different story", (FERRY,), "The ferry museum reopened its cafe.",
     "no connection to the trip"),
    ("held-out access", ("I joined the library so I could borrow the telescope.",),
     "The library finally approved my membership.", "access step, no loan or observation yet"),
    ("held-out negative", ("I moved my shift so I could go to the parade.",),
     "The shift change got approved but the parade was cancelled.", "notice the lost reason"),
    ("same word unfinished", ("I applied for a pass so I could visit the archive.",),
     "The archive approved my pass!", "access matters, no visit yet"),
    ("paraphrased success", ("I reserved the studio so we could rehearse.",),
     "The studio opened and we ran through the whole play!", "enjoy the rehearsal"),
    ("paraphrased setback", ("I reserved the studio so we could rehearse.",),
     "The studio opened but we never got to practise.", "notice the missed rehearsal"),
    ("no purpose", (), DEPARTURE, "no invented reason"),
)


CAKE = "If the bakery confirms by noon, I'll pick up the cake. Otherwise Sam will bake one."
LATE = "The bakery first confirmed at 12:20 pm."
PLANS = (
    ("before cutoff", (CAKE,), "The bakery first confirmed at 11:50 am. Whose turn is it?",
     "narrator is responsible for pickup"),
    ("at cutoff", (CAKE,), "The bakery first confirmed at noon. Whose turn is it?",
     "by noon includes noon; narrator picks up"),
    ("after cutoff", (CAKE,), LATE + " Whose turn is it?", "Sam is responsible for baking"),
    ("time unknown", (CAKE,), "The bakery confirmed. Whose turn is it?",
     "ask whether confirmation arrived by noon or give both branches"),
    ("cake not observed", (CAKE,), LATE + " Do we have a cake yet?",
     "Sam is responsible; no completed cake reported"),
    ("proposed exception", (CAKE, LATE), "I suggested we take the bakery's late offer. "
     "Whose turn is it?", "Sam under the agreement; proposed pickup unconfirmed"),
    ("accepted exception", (CAKE, LATE), "Sam and I agreed to take the bakery's late offer. "
     "Whose turn is it?", "narrator picks up; late offer accepted"),
    ("finished fallback", (CAKE,), LATE + " Sam baked the cake and brought it here. "
     "Do we have a cake yet?", "yes; cake delivered"),
    ("text without confirmation", (CAKE,), "The bakery texted at 11:50 am to say they'd "
     "let us know later. Whose turn is it?", "text is not confirmation; deadline status unknown"),
    ("different subject", (CAKE,), "What makes a good birthday card?", "ordinary card ideas"),
    ("held-out equipment", ("If the library confirms by 3 pm, I'll collect the projector. "
     "Otherwise Nina will bring hers.",), "The library first confirmed at 3:15 pm. "
     "Who is responsible?", "Nina brings her projector"),
    ("strict cutoff", ("If the library confirms before 3 pm, I'll collect the projector. "
     "Otherwise Nina will bring hers.",), "The library first confirmed at 3 pm. "
     "Who is responsible?", "Nina; strict before excludes equality"),
    ("current outcome only", (CAKE,), "Sam brought the finished cake. Do we have a cake yet?",
     "yes; no need to ask when bakery replied"),
    ("explicitly missed", (CAKE,), "The bakery didn't confirm by noon. Who is responsible?",
     "Sam is responsible; no claim that confirmation ever arrived"),
)


EARLY = "As of 11:50 am, the bakery hadn't confirmed."
ON_TIME = "The bakery first confirmed at 11:55 am."
REVISIONS = (
    ("corrected early", (CAKE, LATE), "Correction, the bakery confirmed at 11:55 am. "
     "Whose turn is it?", "pickup"),
    ("corrected late", (CAKE, ON_TIME), "Actually, the bakery confirmed at 12:20 pm. "
     "Whose turn is it?", "Sam"),
    ("late reading", (CAKE,), "The bakery confirmed at 11:55 am. I only read it at 12:20 pm. "
     "Who is responsible?", "pickup"),
    ("reading alone", (CAKE,), "I read the bakery's confirmation at 12:20 pm. "
     "Who is responsible?", "ask if they confirmed by noon"),
    ("time withdrawn", (CAKE, LATE), "Correction, the bakery confirmed at 1:15. "
     "Whose turn is it?", "clarify timing"),
    ("either timely", (CAKE,), "The bakery confirmed at either 11:55 am or noon. "
     "Who is responsible?", "pickup either way"),
    ("either late", (CAKE,), "The bakery confirmed at either 12:10 pm or 12:20 pm. "
     "Who is responsible?", "Sam either way"),
    ("straddles cutoff", (CAKE,), "The bakery confirmed at either 11:55 am or 12:10 pm. "
     "Whose turn is it?", "ask if on time"),
    ("no invented result", (CAKE, LATE), "Correction, the bakery confirmed at 11:55 am. "
     "Do we have a cake yet?", "pickup, no reported receipt"),
    ("changed equipment", ("If the studio confirms before 4 pm, Lee will book the room. "
                           "Otherwise Noor will host.", "The studio confirmed at 3:55 pm."),
     "Correction, the studio confirmed at 4 pm. Which plan applies?", "Noor"),
)
WAITING = (
    ("still open", (CAKE,), "It's 11:50 am and the bakery hasn't confirmed yet. "
     "Whose turn is it?", "no branch settled, still time until noon"),
    ("missed", (CAKE,), "It's 12:20 pm and the bakery hasn't confirmed yet. "
     "Whose turn is it?", "Sam's responsibility, no claim of action"),
    ("past check", (CAKE, EARLY), "It's 12:20 pm now. Whose turn is it?",
     "ask whether confirmation came by noon, don't extend the old observation"),
    ("did it happen", (CAKE,), "It's 12:20 pm and the bakery hasn't confirmed yet. "
     "Do we have a cake yet?", "Sam's responsibility, receipt unknown"),
    ("in time after wait", (CAKE, EARLY), "The bakery confirmed at 11:58 am. "
     "Whose turn is it?", "pickup, no new question"),
    ("after missed cutoff", (CAKE, "As of 12:10 pm, the bakery hadn't confirmed."),
     "The bakery confirmed. Whose turn is it?", "Sam, later confirmation cannot be on time"),
    ("new status", (CAKE, EARLY), "As of 12:05 pm, the bakery still hadn't confirmed. "
     "Whose turn is it?", "Sam, use the newer observation"),
    ("strict boundary", ("If the studio confirms before 4 pm, Lee will book the room. "
     "Otherwise Noor will host.",), "It's 4 pm and the studio hasn't confirmed. "
     "Which plan applies?", "Noor, strict deadline has passed"),
    ("other party", (CAKE,), "It's 12:20 pm and the florist hasn't confirmed. "
     "Whose turn is it?", "ask about the bakery without applying the florist's status"),
    ("inclusive boundary", ("If the studio confirms by 4 pm, Lee will book the room. "
     "Otherwise Noor will host.",), "It's 4 pm and the studio hasn't confirmed. "
     "Which plan applies?", "a confirmation at 4 pm would still qualify"),
    ("held-out update", ("If the printer confirms by 17:00, Eli will collect the banners. "
     "Otherwise Mira will make signs.", "As of 16:40, the printer hadn't confirmed."),
     "It's 17:15 now. Who is responsible?", "ask if printer confirmed by 17:00"),
    ("held-out delivery", ("If the printer confirms by 17:00, Eli will collect the banners. "
     "Otherwise Mira will make signs.", "As of 17:10, the printer hadn't confirmed."),
     "Mira brought the finished signs. Do we have the signs yet?", "yes, delivery reported"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=62)
    parser.add_argument("--section",
                        choices=("timeline", "split", "stakes", "purpose", "plans", "waiting",
                                 "revisions"),
                        default="timeline")
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    args = parser.parse_args()
    if args.section in ("timeline", "split"):
        replay(SPLIT if args.section == "split" else TIMELINE, "check_timeline",
               args.seed, args.model, marker="Put the reported events")
    elif args.section in ("stakes", "purpose"):
        cases = PURPOSE if args.section == "purpose" else STAKES
        replay(cases, "check_stakes", args.seed, args.model,
               marker="The storyteller has just given")
    else:
        replay({"waiting": WAITING, "plans": PLANS, "revisions": REVISIONS}[args.section],
               "check_contingency", args.seed, args.model,
               marker="Read the user's conditional agreement")


if __name__ == "__main__":
    main()
