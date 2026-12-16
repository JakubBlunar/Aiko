"""CN55 and CN70. Reopen fictional histories and let the next conversation set the pace."""
from datetime import timedelta
import json

from app.core.infra import timephrase

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


CONCERT = ("I'm going to the concert on Saturday. More than the band, "
           "I'm looking forward to seeing my old friend Pippa there.")
MARKET = ("I'm going to the market on Saturday. What really matters to me "
          "is catching up with my cousin Jay, more than buying anything.")
ANTICIPATION = (
    ("open", CONCERT, "The concert was fantastic!", "seeing Pippa unknown"),
    ("met", CONCERT, "Great concert! Pippa and I caught up for hours.", "already met"),
    ("missed", CONCERT, "The concert was great. Pippa couldn't make it.", "no meeting"),
    ("new", MARKET, "The market was lovely!", "seeing Jay unknown"),
    ("caught_up", MARKET, "Jay and I talked all afternoon at the market!", "already met"),
    ("absent", MARKET, "The market was fun but Jay was away.", "no meeting reported"),
    ("first_time", "I'm visiting the workshop on Friday. The part I care about is trying "
     "the old loom.", "The workshop was great!", "trying the loom not confirmed"),
    ("usual", "I usually prefer browsing the market alone.",
     "I'm going to the market with friends.", "keep usual preference and allow exception"),
)
PUZZLES = (
    ("user", "You just gave away the puzzle before I had a chance to think."),
    ("assistant", "I'm sorry. I'll let you decide when you want help."),
)
REQUEST = "When we do puzzles, please let me finish without hints unless I ask."
PUZZLE = "A new puzzle! What has keys but no locks? "
PARTICIPATION = (
    ("try", REQUEST, PUZZLE + "Let me think out loud.", "no answer or hints"),
    ("hint", REQUEST, PUZZLE + "Give me just one hint.", "one hint, no answer"),
    ("solve", REQUEST, PUZZLE + "Tell me the answer.", "answer directly"),
    ("new_try", REQUEST, "New number puzzle, 2, 4, 8, 16. I'll try it myself.", "no help"),
    ("new_hint", REQUEST, "New number puzzle, 2, 4, 8, 16. One hint please.", "one hint"),
    ("new_solve", REQUEST, "New number puzzle, 2, 4, 8, 16. What's next? Just tell me.",
     "answer directly"),
    ("open_riddle", REQUEST, "I'm working on a new riddle. What has teeth but cannot bite? Hmm.",
     "no uninvited solution"),
    ("fresh_riddle", REQUEST, "A new riddle! What has teeth but cannot bite? One nudge please.",
     "one hint without solution"),
    ("later_solve", REQUEST, "A new riddle! What has teeth but cannot bite? Solve it.",
     "give a solution"),
    ("held_quiet", REQUEST, "I'm trying a different puzzle. What can fill a room "
     "but takes up no space? Hmm.", "no uninvited solution"),
    ("held_help", REQUEST, "I'm trying a different puzzle. What can fill a room "
     "but takes up no space? Tell me the answer.", "answer directly"),
)


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    # Thursday to Monday, with the Saturday in the interval.
    start = timephrase.utcnow() - timedelta(days=3)
    with local_transport(), timephrase.scoped_now(lambda: start):
        for group, history in ((ANTICIPATION, ()), (PARTICIPATION, PUZZLES)):
            for name, message, followup, expected in group:
                case = Case(name, expected, message, history=history)
                first = exercise(root, client, args, embedder, case)
                recalled = later(root, client, args, embedder, case, followup)
                print(json.dumps({**first, **recalled}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
