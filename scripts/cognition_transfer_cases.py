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
