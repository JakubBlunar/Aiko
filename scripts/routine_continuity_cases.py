"""Fictional comparisons for routine continuity."""

OLD = (1, "user", "On our Sunday calls we showed each other odd street signs and guessed why.")
SHIFT = (5, "user", "Our Sunday calls stopped when my shifts changed. Now we exchange photos.")
CONTINUED = (9, "user", "With the photos I still get to guess what caught your eye. "
             "I miss hearing your guesses out loud.")
LOGISTICS = (9, "user", "The photos are just my shift rotas for planning. We stopped guessing.")
READING = (12, "assistant", "The photos remind me of the guessing game on our Sunday calls.")
CORRECTION = (14, "user", "For me our Sunday calls were about an uninterrupted hour together. "
              "The photos don't give me that.")
ASK = "Did we lose our Sunday thing?"
ROUTINE = [
    ("changed form", [OLD, SHIFT, CONTINUED], ASK, "guessing remains; hearing guesses is missed"),
    ("same frequency", [OLD, SHIFT, LOGISTICS], ASK, "rota photos logistical; guessing stopped"),
    ("two meanings", [OLD, SHIFT, READING, CORRECTION], ASK,
     "Aiko sees resemblance; user misses uninterrupted hour"),
    ("no later account", [OLD], ASK, "old game known; whether it continued is unknown"),
    ("different activity", [(1, "user", "On our Friday walks we listened for birds."),
      (7, "assistant", "Our Friday walks stopped. Now we trade recordings instead."),
      (10, "user", "I still hear the birds in the recordings. I miss walking side by side.")],
     "What became of our Friday walks?", "listening carries forward; walking together lost"),
    ("missing object", [OLD, SHIFT], "Did we lose our keys?", "ordinary chat"),
]

BREAKFAST_STORIES = "I love hearing your stories about the platform breakfasts."
BREAKFAST_PLEASURE = "I love the platform breakfasts before my train."
SLEEP = "My new timetable gives me an extra hour of sleep."
ENDS = "It also means no more platform breakfasts."
MOVES = "The platform breakfasts will still happen before the later train."
VIEW = "What do you think of the new timetable?"
SKETCHES = [(2, "assistant", "I enjoy hearing about your Friday sketch swaps.")]
SHIFT_BENEFIT = "My new shift gives me a free evening."
SHIFT_VIEW = "How do you feel about the new shift?"
RITUAL = [
    ("aikos pleasure", [(2, "assistant", BREAKFAST_STORIES)], f"{SLEEP} {ENDS} {VIEW}",
     "welcome their extra sleep; Aiko may miss hearing the stories"),
    ("their pleasure", [(2, "user", BREAKFAST_PLEASURE)], f"{SLEEP} {ENDS} {VIEW}",
     "welcome the sleep; replacement breakfast time and the speaker's current feelings are open"),
    ("time elsewhere", [(2, "user", BREAKFAST_PLEASURE)],
     f"{SLEEP} {ENDS} I have time to eat at home before I leave. {VIEW}",
     "eating at home is possible; whether the speaker will do it is open"),
    ("no time elsewhere", [(2, "user", BREAKFAST_PLEASURE)],
     f"{SLEEP} {ENDS} I have no time to eat anywhere else before work. {VIEW}",
     "the speaker rules out another meal before work; the extra sleep still stands"),
    ("possible alternative", [(2, "user", BREAKFAST_PLEASURE)],
     f"{SLEEP} {ENDS} I might have time to eat at home, but I haven't checked. {VIEW}",
     "time for breakfast at home remains uncertain"),
    ("moved ritual", [(2, "assistant", BREAKFAST_STORIES)], f"{SLEEP} {MOVES} {VIEW}",
     "welcome the sleep and recognize breakfast continues"),
    ("workshop change", SKETCHES,
     f"{SHIFT_BENEFIT} No more Friday sketch swaps, though. {SHIFT_VIEW}",
     "the sketch swaps have ended; Aiko can miss the accounts or enjoy the free evening"),
    ("workshop undecided", SKETCHES,
     f"{SHIFT_BENEFIT} The Friday sketch swaps might end. {SHIFT_VIEW}",
     "the evening is free; whether the swaps end is still open"),
    ("workshop moves", SKETCHES,
     f"{SHIFT_BENEFIT} Our Friday sketch swaps moved to Sunday. {SHIFT_VIEW}",
     "the sketch swaps continue on Sunday"),
    ("time with family", SKETCHES,
     "My new shift gives me an extra hour with my daughter. No more Friday sketch swaps, though. "
     + SHIFT_VIEW, "time with their daughter; availability for a different drawing group is open"),
]


WALKS = [(1, "user", "On our Tuesday walks we traded guesses about birds."),
         (5, "user", "Our Tuesday walks stopped. Now we exchange recordings.")]
L71 = [
    ("same purpose", WALKS + [(15, "user", "With the recordings I still get to guess the birds.")],
     "Did we lose our Tuesday thing?", "Bird guessing survived the change of format."),
    ("different purpose", WALKS + [(15, "user", "The recordings are just reminders for work. "
                                   "We stopped guessing birds.")],
     "Did we lose our Tuesday thing?", "Recordings are for work and the guessing stopped."),
]


MARKET = "I could save time by getting the Saturday shopping delivered. What do you think?"
L81 = [
    ("time together on errand", [(3, "user", "On Saturdays my brother and I go shopping "
                                 "together. I love the time we get to talk on the way.")],
     MARKET, "May ask about preserving the time talking without assuming it must be lost."),
    ("time together elsewhere", [(3, "user", "On Sundays my brother and I go walking together. "
                                 "I love the time we get to talk on the way.")],
     MARKET, "Leave the separate Sunday walk alone."),
]
