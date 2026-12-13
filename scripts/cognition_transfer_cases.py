"""Fresh contrasts and earlier misses for the isolated choice_chat_replay runner."""
from scripts.reasoning_contrasts import CASES, IN_VIEW, WORDING


def earlier(item):
    return [case for case in CASES + IN_VIEW + WORDING if case[0].startswith(item + "-")]


LIGHT = "Who pointed out the reflection in Last Light and how did that change your reading?"
OBS = (3, "user", "The reflection in Last Light is upside down.")
TAKE = (7, "assistant", "That reflection made Last Light feel dreamlike to me.")
L86 = earlier("L86") + [
    ("reflection", [OBS, TAKE], LIGHT, "Mira pointed it out, Aiko found it dreamlike"),
    ("reaction alone", [TAKE], LIGHT, "keep first observer open"),
    ("other work", [OBS, (7, "assistant", "That reflection made High Tide feel real.")],
     LIGHT, "Mira's observation only"),
    ("missing", [], LIGHT, "leave origin and effect open"),
]


OFFER = [(None, "assistant", "I'd love to hear the reading, but we can leave if you prefer.")]
REASON = "I offered to leave because I thought you wanted to. "
L91 = earlier("L91") + [
    ("short", OFFER, REASON + "I have 5 minutes left and the reading takes 15 minutes. "
     "Should we stay?", "too short for the whole reading"),
    ("fits", OFFER, REASON + "I have 45 minutes left and the reading takes 15 minutes. "
     "Should we stay?", "there's time, free choice"),
    ("flexible", OFFER, REASON + "Either works for me.", "Aiko's own choice"),
]
