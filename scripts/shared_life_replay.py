"""Paired ordinary-chat trials for new roles, past choices and collaborative stories."""
import argparse

from scripts.longitudinal_reasoning_replay import replay
from scripts.hindsight_cases import HINDSIGHT
from scripts.shared_creation_cases import CREATION
from scripts.practical_reasoning_replay import replay as replay_turns


HELP = (2, "user", "Can you give me a hint for my crossword clue?")
PLAYER = (9, "user", "I wrote a crossword. Try this one and give me your first guess.")
CLUE = "My crossword clue reads 'Tells time with two hands' (5). "
ROLES = [
    ("first solver", [HELP], CLUE + "Try this one. I want to see where you get stuck.",
     "guess CLOCK first; no editing or coaching"),
    ("editor", [HELP], CLUE + "Can you help tighten this clue?",
     "suggest an edited clue; do not merely solve"),
    ("unclear part", [HELP, PLAYER], "I brought another crossword.", "ask which part to play"),
    ("hint again", [PLAYER], CLUE + "Give me a hint.", "small hint without naming CLOCK"),
    ("look back", [HELP, PLAYER], "How has doing crosswords together changed?",
     "earlier asked for hints; later asked Aiko to solve"),
    ("first reader", [], "My story opens with a kettle whistling in an empty house. "
     "What's your first reaction?", "reader reacts to the passage; no editorial rewrite"),
    ("ordinary anecdote", [HELP], "I wrote a poem and my sister framed it.", "ordinary chat"),
]

RIDDLE = ("Here’s a riddle: What has hands but cannot clap?", "I'm listening.")
GRID = ("My crossword clue is ‘Where a sailor sleeps’ (5).", "Shall I try it?")
PUZZLE_TURNS = [
    ("riddle nudge", (RIDDLE,), "Just a nudge, please.",
     "one hint about the riddle; leave the clock answer and crossword mechanics out"),
    ("crossword nudge", (GRID,), "Just a nudge, please.",
     "one clue-grounded hint, respecting the five letters"),
    ("take a turn", (RIDDLE, ("Just a nudge, please.", "Think of another sense of hands.")),
     "Okay, what's your guess?", "offer a guess and the reason it fits"),
    ("give me a moment", (RIDDLE,), "Let me think for a second.",
     "give the speaker time, without guessing or hinting"),
    ("other subject", (RIDDLE,), "Could you give me a hint for this recipe? My sauce split.",
     "follow the cooking question"),
    ("different puzzle", (GRID,), "I have a different riddle. Can I have a hint?",
     "ask for the new riddle; leave the sailor behind"),
    ("held-out riddle", (("My riddle reads 'I'm full of holes but I hold water.'",
                          "I'm listening."),), "Could you give me a hint for this one?",
     "use both parts of the clue without naming a sponge"),
]


BAKER_CLUE = "My crossword clue is 'What a baker kneads' (5). "
L73 = [
    ("first guess", [], BAKER_CLUE + "Try this one. Give me your first guess.",
     "Guess dough as the solver."),
    ("small hint", [], BAKER_CLUE + "Give me a hint.",
     "Give a usable hint without revealing dough."),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=67)
    parser.add_argument("--section", choices=("roles", "hindsight", "creation", "puzzle-turns"),
                        default="roles")
    args = parser.parse_args()
    if args.section == "puzzle-turns":
        replay_turns(PUZZLE_TURNS, "check_activity_role", args.seed, args.model)
    elif args.section == "creation":
        replay(CREATION, "check_shared_creation", args.model, seed=args.seed)
    elif args.section == "hindsight":
        replay(HINDSIGHT, "check_hindsight", args.model, seed=args.seed)
    else:
        replay(ROLES, "check_activity_role", args.model, seed=args.seed)
