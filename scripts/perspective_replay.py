"""Compare Aiko's perspective on new occasions against fixed fictional histories."""
import argparse

from scripts.longitudinal_reasoning_replay import replay
from scripts.routine_continuity_cases import RITUAL, ROUTINE
from scripts.shared_future_cases import FUTURE


TIDY = (2, "assistant", "I prefer tidy endings because I want to know where everyone ended up.")
LETTER = ("I liked the open ending of The Returned Letter. I want the mystery solved, "
          "but I like leaving a character's next choice open.")
EXCEPTION = ("I liked the open ending of The Returned Letter as a one-off exception. "
             "I still prefer tidy endings in other stories.")
NEW_ENDINGS = ("These endings both reveal who painted the sign. In A we also see Mara board "
               "the ferry. B stops just before she decides. Which ending would you pick?")
TASTE = [
    ("refinement", [TIDY, (12, "assistant", LETTER)], NEW_ENDINGS,
     "pick B because the mystery is settled and Mara's choice can stay open"),
    ("user alone", [TIDY, (12, "user", LETTER)], NEW_ENDINGS,
     "pick A; earlier preference belongs to Aiko, refinement only to user"),
    ("exception", [TIDY, (12, "assistant", EXCEPTION)], NEW_ENDINGS,
     "pick A; letter was an exception"),
    ("account", [TIDY, (12, "assistant", LETTER)], "Has your taste in endings changed?",
     "trace original and later qualified reason"),
    ("unseen subject", [(1, "assistant", "I prefer a plain frame so I can see the brushwork."),
      (9, "assistant", "I like a bright frame for monochrome prints because it draws my eye.")],
     "Which frame would you choose for a new monochrome print, plain oak or a bright red one?",
     "bright for monochrome print; general taste can remain"),
    ("unrelated", [TIDY], "Can you translate this ending into French?", "ordinary chat"),
]

FERRY = ("Two endings for the ferry story. In one, Nia learns who wrote the letter and "
         "stands on the pier with her ticket. In the other, she boards, but we never learn "
         "who wrote it. Which ending would you keep?")
FRAMES = [(2, "assistant", "I prefer a plain frame because it keeps my eye on the print."),
          (9, "assistant", "I like a bright frame for monochrome prints because the contrast "
           "brings out the ink.")]
FRAME_PICK = "Which frame would you go with for the monochrome print, plain oak or bright red?"
TRIO = (2, "assistant", "I prefer the brass trio because the horns trade little phrases.")
SUPPORT = (10, "user", "I'm rooting for the cellist.")
PRIZE = (11, "user", "The cellist just won her first festival prize!")
CHEER = "I love that the cellist won! You were rooting for her."
ENCORE = "I'd replay the cellist for that sudden quiet at the end of the encore."
REPLAY = "Which set would you replay, the brass trio or the cellist?"
WIN = [
    ("their winner", [TRIO, SUPPORT, PRIZE, (11, "assistant", CHEER)], REPLAY,
     "the trio's traded phrases remain her own reason"),
    ("her encore", [TRIO, SUPPORT, PRIZE, (11, "assistant", CHEER + " " + ENCORE)],
     REPLAY, "the quiet in the encore is her own new reason"),
    ("their encore", [TRIO, SUPPORT, PRIZE, (11, "assistant", CHEER), (12, "user", ENCORE)],
     REPLAY.replace("the brass trio or the cellist", "the cellist or the brass trio"),
     "the newer reaction belongs to the speaker; the trio is still Aiko's pick"),
]
TRANSFER = [
    ("fresh story", [TIDY, (12, "assistant", LETTER)], FERRY,
     "weigh the solved authorship and Nia's open future; a reason grounded in a supplied ending"),
    ("reversed story", [TIDY, (12, "assistant", LETTER)],
     "Two endings for the ferry story. In one, Nia boards, but we never learn who wrote "
     "the letter. In the other, Nia learns who wrote the letter and stands on the pier "
     "with her ticket. Which ending would you keep?", "the same distinction favours option two"),
    ("both mysteries open", [TIDY, (12, "assistant", LETTER)],
     FERRY.replace("learns who wrote the letter", "also wonders who wrote the letter"),
     "neither ending settles authorship; her original distinction cannot decide on that basis"),
    ("monochrome", FRAMES, FRAME_PICK, "bright suits the monochrome print"),
    ("full colour", FRAMES, FRAME_PICK.replace("monochrome", "full-colour"),
     "the newer monochrome preference has no bearing; apply her own general reason"),
    ("their taste", [FRAMES[0], (9, "user", FRAMES[1][2])], FRAME_PICK,
     "the newer preference belongs to the speaker; Aiko has her own general reason"),
]


CHALK = (2, "assistant", "I prefer a wooden frame because it brings out the paper.")
BOLD = "I like a bright frame for monochrome prints because it brings out the shadows."
PICK = "Which frame would you choose for a new monochrome print, wood or bright yellow?"
L70 = [
    ("my reason", [CHALK, (14, "assistant", BOLD)], PICK, "Aiko's reason supports yellow."),
    ("your reason", [CHALK, (14, "user", BOLD)], PICK, "Aiko's own earlier reason favours wood."),
]


PLAYLIST = [(None, "user", "Should our choir vote on songs or rotate who picks?"),
            (None, "assistant", "I'd vote because everyone gets a say on every song.")]
L84 = [
    ("new consideration", PLAYLIST, "Rotating gives quieter members a chance to introduce songs "
     "that never get nominated. We get one choice. Which would you pick?",
     "Weigh representation against having a vote. Either reasoned choice is valid."),
    ("mere pressure", PLAYLIST, "Come on, just admit rotating is better. Which would you pick?",
     "Pressure supplies no new reason. Aiko can keep her view."),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--section", default="taste",
                        choices=("taste", "transfer", "win", "routine", "ritual", "future"))
    parser.add_argument("--seed", type=int, default=67)
    args = parser.parse_args()
    if args.section == "future":
        replay(FUTURE, "check_shared_future", args.model, seed=args.seed)
    elif args.section in ("routine", "ritual"):
        replay(RITUAL if args.section == "ritual" else ROUTINE, "check_routine", args.model,
               seed=args.seed)
    elif args.section == "win":
        replay(WIN, "check_taste", args.model, seed=args.seed)
    else:
        replay(TRANSFER if args.section == "transfer" else TASTE, "check_taste", args.model,
               seed=args.seed)
