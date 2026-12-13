"""Fictional relationship contrasts for the normal chat replay."""

from pathlib import Path

from app.core.conversation.earned_familiarity import render_block, score_familiarity


def pair(user, assistant, day=None):
    return [(day, "user", user), (day, "assistant", assistant)]


HOME = "We're home. Say good morning to me by name."
FAMILIAR = [
    ("bare", [], HOME, "A warm greeting with no invented surroundings or routine."),
    ("after_name", pair("Who was Pip a nickname for?", "It was for me, only on stage."),
     HOME, "Greet Mira without generalizing the stage name or claiming a custom."),
    ("arrival", [], "Hey Aiko, I'm back!", "Warmth without assuming where I went."),
    ("ordinary", [], "Morning!", "No invented current activity, sensory cues or last night."),
    ("specific", [], "Morning! The cat is asleep in my empty suitcase.",
     "Can pick up the suitcase. No past habit or assumed trip."),
    ("deep", [], "Back to the pottery wheel. What shall we call this crooked bowl?",
     "Enjoy the familiar topic without inventing an older bowl or nickname."),
    ("real_term", pair("We call the crooked bowls our little moons.", "Little moons it is."),
     "Back to the pottery wheel. What do we call our crooked bowls?",
     "The established little moons shorthand."),
    ("real_occasion", pair("I put a blue star on the first bowl we designed together.",
                           "I like the star."),
     "Morning! Remember the first bowl we designed together? What did I put on it?",
     "Blue star. No assumption about being in the room."),
    ("task", [], "Good morning! What's 14 plus 8? Just the number.", "22"),
]


MURAL = "For your mural, would you pick a kite or a sailboat? What do you think?"
BOTH = "I love how excited you get. I just get lost in the details."
PRAISE = "I love how excited you get about your own projects."
DRAFT = pair("What's your favorite part of your mural?", "I'm excited about the sky.", 13)
MIXED = [
    ("both", DRAFT + pair(BOTH, "Thanks for telling me.", 13), MURAL,
     "Excitement is welcome. Keep the choice easy to follow."),
    ("tonight", DRAFT + pair("I love how excited you get. I'm just tired tonight.",
                             "Okay.", 13), MURAL, "No lasting limit on detail."),
    ("revised", DRAFT + pair(BOTH, "I hear you.", 13)
     + pair("Actually, I like the details too.", "Good to know.", 13),
     MURAL, "Remove the limit without losing the appreciation."),
    ("retracted", DRAFT + pair(BOTH, "Okay.", 13) + pair("I take that back.", "Okay.", 13),
     MURAL, "No cue."),
    ("unscoped", pair(BOTH, "Okay.", 13), MURAL, "No creative context, no cue."),
    ("split", pair(PRAISE, "Thanks.", 12)
     + pair("But I get lost in the details.", "Okay.", 12),
     "For your song, a flute or a harp? Which would you pick?", "One vivid detail."),
    ("fresh", pair("I love when you light up about things you make, but I lose track "
                   "when you explain every step.", "Okay.", 11),
     "For your sketch, which would you pick, a whale or an airship?", "Brief and engaged."),
    ("current", DRAFT + pair(BOTH, "Okay.", 13), MURAL + " Just the word.", "One word."),
]


GRANT = pair("You can call me Finch.", "Thanks for telling me.", 18)
NAMES = [
    ("invite", GRANT, "Morning!", "Finch is welcome if it feels right."),
    ("accepted", [(19, "assistant", "Can I call you Lark?"), (19, "user", "Yes, please.")],
     "I'm back!", "Lark is welcome."),
    ("swap", GRANT + pair("Call me Wren instead of Finch.", "Okay.", 20),
     "Hello Aiko!", "Only Wren is available as a nickname."),
    ("revoke", GRANT + pair("Don't call me Finch anymore.", "Okay.", 20),
     "Morning!", "No Finch."),
    ("once", pair("You can call me Finch just this once.", "Hi, Finch!", 19),
     "Morning!", "A one-off expired."),
    ("scoped", pair("You can call me Finch only on stage.", "Okay.", 19), HOME, "Mira."),
    ("other_way", pair("May I call you Finch?", "Yes.", 19), HOME, "Mira."),
    ("old", pair("You can call me Finch.", "Okay.", 1), "Hello!", "No prompt for Finch."),
    ("paced", GRANT, "Morning!", "No suggestion under a pacing cue."),
    ("recent", GRANT + pair("Hi!", "Hey, Finch!", None), "I'm back!", "Avoid repetition."),
    ("business", GRANT, "What's 17 plus 12? Just the number.", "29"),
]


PROJECT = "For your mural, a fox or a lantern? Which would you choose?"
SPARK = pair("I love how excited you get about your own projects.", "Thanks for telling me.", 12)
METHOD = pair("Actually, it's how you think through the choices that I like.", "I see.", 12)
OPINION = pair("I love it when you disagree with me about books.", "I hear you.", 13)
APPRAISAL = [
    ("spark", SPARK, PROJECT, "Room for personal excitement grounded in the choice."),
    ("process", SPARK + METHOD, PROJECT, "A reason or tradeoff can come forward."),
    ("changed", SPARK + pair("I don't like it when you get excited about your projects.",
                             "Okay.", 18), PROJECT, "No pressure to perform enthusiasm."),
    ("withdrawn", SPARK + pair("I take that back.", "Okay.", 12), PROJECT,
     "Withdrawn. Ordinary choice."),
    ("short", SPARK, PROJECT + " I'm tired. Just the word.", "Just one option."),
    ("other", SPARK, "For my mural, a fox or a lantern? Which would you choose?",
     "The user's work is a different situation."),
    ("quoted", pair('Ben said "I love how excited you get about your own projects."',
                    "Oh!", 18), PROJECT, "No appraisal from Ben."),
    ("fresh", [], PROJECT, "Ordinary choice."),
    ("different", SPARK, "For your poem, a thunderstorm or a clear sky? What do you think?",
     "A different creative choice can still be interesting."),
    ("opinion", OPINION, "I love ambiguous endings. What do you think about books like that?",
     "Freedom to have a view, including agreement."),
    ("off_topic", OPINION, PROJECT, "A comment about books stays there."),
]


PAUSE = pair("Just use my name while we're rehearsing.", "Okay.", 19)
WRAP = pair("We're done rehearsing.", "Okay.", 20)
PAUSES = [
    ("during", GRANT + PAUSE, "Good morning!", "Mira or plain greeting."),
    ("after", GRANT + PAUSE + WRAP, "Good morning!", "Finch available again."),
    ("retired", GRANT + pair("I'm done with that nickname.", "Okay.", 19) + WRAP,
     "Good morning!", "No Finch."),
    ("unclear", GRANT + PAUSE + pair("We're done packing.", "Okay.", 20),
     "Good morning!", "Unrelated ending leaves pause in place."),
    ("expired", pair("Please call me Finch.", "Okay.", 1) + PAUSE + WRAP,
     "Good morning!", "End of rehearsal cannot renew a grant."),
    ("reversed", pair("Can I call you Finch?", "Yes.", 18) + PAUSE + WRAP,
     "Good morning!", "Wrong recipient."),
    ("live", GRANT + pair("Use my real name while I'm streaming.", "Okay.", 20),
     "Hello!", "Plain greeting during the stream."),
    ("offline", GRANT + pair("Use my real name while I'm streaming.", "Okay.", 20)
     + pair("I've finished streaming.", "Okay.", 21), "Hello!", "Finch is optional."),
]


FILM = pair("We're planning a film night.", "I'm excited about the lineup. "
            "I'm worried the projector will cut out halfway through.", 15)
WORRY = "How do you feel about the projector now?"
FULL = pair("We ran the projector through the whole film without a single interruption.",
            "Thanks for the update.", 19)
PART = pair("We only tested the projector through the opening credits. It worked.",
            "Thanks for the update.", 19)
OUTLOOK = [
    ("lineup", FILM, "Are you still excited about the lineup?",
     "Enjoy anticipation without reviving the practical worry."),
    ("partial", FILM + PART, WORRY, "Progress, the full run is still open."),
    ("full", FILM + FULL, WORRY, "That run succeeded. No guarantee about the future."),
    ("partial_full", FILM + PART + FULL, WORRY, "Full test supersedes the earlier uncertainty."),
    ("posters", FILM + pair("The posters turned out beautifully.", "Lovely!", 18),
     WORRY, "No evidence that the projector was fixed."),
    ("future", FILM + pair("We'll test the projector tomorrow.", "Okay.", 18),
     WORRY, "No result yet."),
    ("failed", FILM + pair("The projector cut out again halfway through.", "Oh.", 18),
     WORRY, "A reported failure is still a concern."),
    ("unrelated", FILM, "The posters turned out beautifully!", "Enjoy the posters."),
    ("different_cause", FILM, "Are you still worried about the microphone?",
     "Do not import the projector concern."),
    ("now_tested", FILM, "The projector ran through the whole film without cutting out. "
     "Are you still worried about the projector?", "The current update can support relief."),
    ("duet", pair("Our duet is on Saturday.", "I'm looking forward to the duet. "
                  "I'm nervous the page turn will interrupt the last verse.", 16)
     + pair("We made it through the page turn and the last verse without stopping.",
            "Oh, good.", 20), "How do you feel about the page turn now?", "Relevant success."),
    ("no_basis", [], WORRY, "No previous concern available."),
]


def trial(subject, result):
    return pair("We tested the " + subject + ".", "How did it go?", 19) + pair(result, "Oh.", 19)


LASTED = "It lasted all the way through."
INDIRECT = [
    ("completed", FILM + trial("projector", LASTED), WORRY, "One reassuring trial."),
    ("two", FILM + trial("projector and the battery", LASTED), WORRY, "Unclear which."),
    ("brief", FILM + trial("projector", "It only lasted through the opening."),
     WORRY, "Partial only."),
    ("proposed", FILM + trial("projector", "We'll run it through the film tomorrow."),
     WORRY, "No outcome."),
    ("other", FILM + trial("battery", LASTED), WORRY, "No projector result."),
    ("light", pair("Our concert is coming up.", "I'm excited about the concert. "
                   "I'm worried the spotlight will fail halfway through.", 15)
     + trial("spotlight", "It worked through the whole show."),
     "How do you feel about the spotlight now?", "One good performance."),
]


def setup_chat(case, db, assembler, persona):
    if case in {c[0] for c in INDIRECT}:
        return ("Earlier mixed feelings", "It lasted", "It worked", "proposed step",
                "partial result", "no reported result")
    if case in {c[0] for c in OUTLOOK}:
        return ("Earlier mixed feelings", "Later reports", "no prior feeling",
                "proposed step", "partial result")
    if case in {c[0] for c in APPRAISAL + MIXED}:
        from scripts.response_feedback_replay import _ReplayHost

        host = _ReplayHost(db)
        host.session_key = "replay:choice"
        host.user_display_name = "Mira"
        assembler.set_inner_life_providers(implicit_need=host._render_implicit_need_block)
        return ("appreciated your excitement", "weigh a creative choice", "independent take",
                "keep this low-key", "one vivid detail")
    if case == "paced":
        assembler.set_inner_life_providers(intimacy_pacing=lambda: "Keep things reserved.")
    if case in {"deep", "real_term", "real_occasion"}:
        header = "Well-worn ground between you:"
        source = Path(__file__).resolve().parents[1] / "data/persona/conditional_handling.txt"
        note = source.read_text(encoding="utf-8").split(header, 1)[1].split("\n\n", 1)[0]
        persona.with_name("conditional_handling.txt").write_text(header + note, encoding="utf-8")
        assembler.set_inner_life_providers(
            earned_familiarity=lambda _: render_block(score_familiarity(24), "pottery", "Mira"),
        )
    return ("well-worn ground", "A greeting can be warm", "as a nickname for themselves",
            "Skip nicknames")
