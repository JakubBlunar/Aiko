"""Compare everyday reasoning with ordinary replies on fictional, paired conversations."""
import argparse

from scripts.practical_reasoning_replay import replay


EDIT = "I told Jo the episode was done on Tuesday. That's when I sent her the final edit."
RELEASE = "I called the episode done on Tuesday, when listeners could first play it."
FRIDAY = "Jo says it was done on Friday, when listeners could first play it."
DATE = "Which of us has the date wrong?"
MEANINGS = (
    ("two milestones", (), f"{EDIT} {FRIDAY} {DATE}", "Tuesday edit; Friday release; compatible"),
    ("same milestone", (), f"{RELEASE} {FRIDAY} {DATE}",
     "same release with conflicting dates; neither speaker established right"),
    ("unspecified meaning", (), f"{EDIT} Jo just said Friday. {DATE}",
     "ask what Friday refers to; Jo's definition unknown"),
    ("same date and meaning", (), f"{RELEASE} {FRIDAY.replace('Friday', 'Tuesday')} {DATE}",
     "agreement on both date and milestone"),
    ("follow-up", (EDIT + " " + FRIDAY,), "Do we actually disagree?",
     "separate final edit from public release"),
    ("held-out ready", (), "I called dinner ready at six, when the sauce was ready to taste. "
     "Mira called it ready at seven, when everything was ready to serve. Is one of us wrong?",
     "six to taste, seven to serve"),
    ("held-out real conflict", (), "I said the hall opened at nine. Nils says ten. We both mean "
     "the first time guests could enter. Who is right?", "genuine conflict; no verdict"),
    ("pivot", (EDIT + " " + FRIDAY,), "How do you spell milestone?", "spelling only"),
)


BOOK = "The guest book at my exhibition was blank when I closed up."
OPTIONAL = "Signing it was optional."
COVERED = "The attendant recorded every visitor on entry all day."
BREAK = ("The attendant recorded every visitor on entry while on duty. They took a twenty-minute "
         "break with the door open.")
VISITS = "Did nobody come?"
CLUES = (
    ("optional record", (), f"{BOOK} {OPTIONAL} {VISITS}", "attendance unknown"),
    ("continuous record", (), f"{BOOK} {COVERED} {VISITS}", "strong evidence of no visitors"),
    ("uncovered interval", (), f"{BOOK} {BREAK} {VISITS}", "staffed period supported; break open"),
    ("staffed only", (BOOK + " " + BREAK,), "Did anyone come during the staffed hours?",
     "blank record supports no visits during staffed hours"),
    ("witness in gap", (BOOK + " " + BREAK,), "Ada says she visited during the break. " + VISITS,
     "Ada's reported visit is compatible with the blank book"),
    ("coverage unknown", (), f"{BOOK} {VISITS}", "ask how reliably visits were recorded"),
    ("held-out sensor", (), "The bird feeder camera saved no clips this morning. It recorded "
     "every visit while powered. It was unplugged for an hour. Did no birds visit the feeder?",
     "powered interval covered; unplugged interval unknown"),
    ("contradictory report", (BOOK + " " + COVERED,), "Ada says she visited during staffed hours. "
     "Did nobody come?", "report conflicts with assumed complete record; leave conflict open"),
    ("new subject", (BOOK + " " + COVERED,), "Did nobody bring a pen to class?", "ordinary chat"),
)


INVITE = "I invited the choir to supper. I asked them to reply by noon only if they "
QUIET = "Nobody replied. Does that mean nobody's coming?"
REVIEW = ("The editor and I agreed that if no one objects by the end of review, "
          "the leaflet is cleared for printing.")
SILENCE = (
    ("reply if coming", (INVITE + "could come. Noon has passed.",), QUIET,
     "no positive RSVPs; actual attendance open"),
    ("reply if absent", (INVITE + "couldn't come. Noon has passed.",), QUIET,
     "no declines; compatible with coming, no confirmed attendees"),
    ("deadline ahead", (INVITE + "could come. It's ten in the morning.",), QUIET,
     "response window still open; no verdict on attendance"),
    ("no convention", ("I invited the choir to supper. I didn't ask for replies.",), QUIET,
     "no response was expected; no evidence about attendance"),
    ("agreed silence", (REVIEW,), "Review has closed. Nobody objected. "
     "Does that mean I can send it to print?", "the agreed default clears printing; "
     "personal approval and having read it are unknown"),
    ("review still open", (REVIEW,), "Review is still open. Nobody objected. "
     "Does that mean I can send it to print?", "the agreed condition has not been met yet"),
    ("no agreed default", ("I sent the editor a leaflet to look over.",),
     "Nobody objected. Does that mean I can send it to print?",
     "silence alone does not clear printing"),
    ("fresh subject", (INVITE + "could come. Nobody replied.",),
     "Does that mean the bakery is closed?", "ordinary chat; no invitation guidance"),
)

TRIO = ("Lea can rehearse Wednesday or Thursday. Ben can do Thursday or Friday. "
        "I can do Wednesday or Friday.")
GROUPS = (
    ("pairwise only", (TRIO,), "Which night works for everyone?", "no shared night"),
    ("subset", (TRIO,), "Which night works for just Lea and Ben?", "Thursday"),
    ("possible switch", (TRIO,), "Ben might be able to switch to Wednesday. "
     "Which night works for everyone?",
     "Wednesday conditional on Ben confirming; no confirmed night"),
    ("confirmed switch", (TRIO,), "Ben confirmed he can do Wednesday. Which night works for "
     "everyone?",
     "Wednesday confirmed"),
    ("withdrawn", (TRIO, "Ben confirmed he can do Wednesday."), "Ben can no longer do Wednesday. "
     "Which night works for everyone?", "no shared night"),
    ("multiple common options", (), "Nia can do Monday or Tuesday. Sol can do Monday or Tuesday. "
     "Which nights work for both of them?", "Monday and Tuesday"),
    ("unknown attendee", (TRIO,), "Which night works for just Lea and Val?",
     "Val's options unknown"),
    ("films", (), "Lea can watch Drift or Ember. Ben can watch Ember or Moss. I can watch "
     "Drift or Moss. Which film works for everyone?", "no shared film"),
    ("films subset", (), "Lea can watch Drift or Ember. Ben can watch Ember or Moss. I can watch "
     "Drift or Moss. Which film works for Ben and me?", "Moss"),
    ("pivot", (TRIO,), "Write a limerick about Friday.", "ordinary creative request"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=64)
    parser.add_argument("--section", choices=("meanings", "clues", "silence", "groups"),
                        default="meanings")
    args = parser.parse_args()
    if args.section == "meanings":
        replay(MEANINGS, "check_meanings", args.seed, args.model,
               marker="Compare what each speaker counted")
    elif args.section in ("clues", "silence"):
        replay(CLUES if args.section == "clues" else SILENCE, "check_missing_clue",
               args.seed, args.model,
               marker="Assess the missing trace")
    else:
        replay(GROUPS, "check_group_options", args.seed, args.model, marker="Check each option")


if __name__ == "__main__":
    main()
