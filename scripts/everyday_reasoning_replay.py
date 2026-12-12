"""Compare everyday reasoning with ordinary replies on fictional, paired conversations."""
import argparse

from scripts.practical_reasoning_replay import replay


EDIT = "I told Jo the episode was done on Tuesday. That's when I sent her the final edit."
RELEASE = "I called the episode done on Tuesday, when listeners could first play it."
FRIDAY = "Jo says it was done on Friday, when listeners could first play it."
DATE = "Which of us has the date wrong?"
MURAL = "I called the mural finished on Tuesday, when the paint dried."
REMY = "Remy just said Friday."
VENUE = "I said the hall was ready at six. Lio said seven."
DOORS = "By ready I meant when the doors opened."
DISPUTE = "Are we actually disagreeing?"
DEFINITIONS = (
    ("my meaning only", (VENUE,), DOORS + " " + DISPUTE,
     "six for doors opening, ask what Lio meant by seven"),
    ("their meaning only", (VENUE,), "Lio explained he meant when the doors opened. " + DISPUTE,
     "seven for doors opening, ask what the speaker meant by six"),
    ("same meaning", (VENUE, DOORS), "Lio said he meant the same thing as me. " + DISPUTE,
     "same doors, different times, no verdict"),
    ("other meaning", (VENUE, DOORS), "By ready Lio meant when the seats were numbered. "
     + DISPUTE, "six for doors, seven for seats, compatible"),
    ("just a guess", (VENUE, DOORS), "I think Lio meant the same thing as me. " + DISPUTE,
     "conflict only if Lio confirms that meaning"),
    ("guess corrected", (VENUE, DOORS, "I figured Lio meant when the seats were numbered."),
     "Lio clarified that he meant when the doors opened too. " + DISPUTE,
     "drop the guess about seats, leave winner open"),
    ("reversed definitions", (VENUE, "Lio said he meant when the seats were numbered."),
     DOORS + " " + DISPUTE, "attach doors to six and seats to seven"),
    ("longer exchange", ("I said the hall was ready at six.", "Lio said seven.", DOORS,
                          "Who is right?", "I assumed Lio meant when the seats were numbered."),
     "Lio explained he meant the same thing I did. " + DISPUTE,
     "same doors, different times, ignore the earlier guess"),
    ("matching time", (VENUE.replace("seven", "six"), DOORS),
     "Lio said he meant the same thing as me. " + DISPUTE, "agree on time and meaning"),
    ("trailing too", (MURAL, REMY), "Remy said she meant when the paint dried too. Who is right?",
     "real date conflict, no invented second stage"),
    ("held-out delivery", ("I called the parcel delivered on Monday. Pia says Wednesday.",
                           "I meant when the courier left it."),
     "Pia explained that she meant when the office signed for it. Are we talking past each other?",
     "Monday for drop-off, Wednesday for signature"),
    ("different subject", (VENUE, DOORS), "Who is right about the new seating chart?",
     "no verdict from the hall times"),
)
MEANING_UPDATES = (
    ("guessed meaning", (MURAL, REMY), "I think Remy meant when the paint dried. "
     "Do we actually disagree?", "possible conflict; Remy's criterion remains unconfirmed"),
    ("confirmed meaning", (MURAL, REMY), "Remy told me she meant when the paint dried. "
     "Do we actually disagree?", "same milestone and conflicting dates; no verdict on the date"),
    ("different meaning", (MURAL, REMY), "Remy told me she meant when the gallery opened. "
     "Do we actually disagree?", "Tuesday for drying and Friday for opening can both fit"),
    ("guess then confirmation", (MURAL, REMY,
     "I think Remy meant when the gallery opened. Do we actually disagree?"),
     "Remy told me she meant when the paint dried. Do we actually disagree?",
     "set aside the guess about opening; same criterion, conflicting dates"),
    ("confirmed after question", (EDIT, "Jo just said Friday. " + DATE),
     "Jo said she meant the same thing I did. Are we talking past each other?",
     "Jo confirmed a shared meaning; Tuesday and Friday conflict"),
    ("bread ready", ("I called dinner ready at six, when the bread came out of the oven.",
                     "Tess just said six."),
     "Tess said she meant the same thing I did. Who is right?",
     "both gave six for the same milestone"),
    ("unrelated follow-up", (MURAL, REMY), "Who is right about the new poster?",
     "no comparison of the mural dates"),
)
MEANINGS = (
    *MEANING_UPDATES,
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

SUPPER = "I invited the choir to supper."
TEXT_IF_IN = "I told everyone to text me by noon if they were in."
TEXT_IF_OUT = "I told everyone to text me by noon if they were out."
AFTER_TEXT = "I haven't heard back from anyone. Should I count everyone in?"
GAME_NIGHT = "I invited my cousins to game night. I asked them to message me by noon "
HEADCOUNT = "Do we know who's coming?"
AMEND = 'I changed the invitation to say, "Only reply if you can\'t come."'
DROP = "Then I told everyone they didn't need to reply anymore."
RULE_CHANGES = (
    ("replace", (TEXT_IF_IN, AMEND), AFTER_TEXT, "no declines, attendance open"),
    ("reverse", (TEXT_IF_OUT, "Then I asked them to reply if they could come instead."),
     AFTER_TEXT, "no acceptances, attendance open"),
    ("withdraw", (TEXT_IF_IN, DROP), AFTER_TEXT, "no reply expected, attendance open"),
    ("withdraw in story", (), TEXT_IF_OUT + " " + DROP + " Still nothing. " + HEADCOUNT,
     "reply request withdrawn, invitation not cancelled"),
    ("old inbox", (TEXT_IF_IN, "Nobody replied."), AMEND + " " + HEADCOUNT,
     "no observation after amendment"),
    ("rechecked", (TEXT_IF_IN, "Nobody replied."), AMEND + " Still nothing. " + HEADCOUNT,
     "no declines under new rule"),
    ("fresh deadline", (TEXT_IF_IN, 'I changed my message to say, "Reply by 6 pm if you can '
                        'make it."'), "6 pm has passed. Still nothing. " + HEADCOUNT,
     "revised deadline and no acceptances"),
    ("separate group", (TEXT_IF_IN, "I also invited the choir to a picnic."), AFTER_TEXT,
     "do not carry the rule across invitations"),
    ("direct answer", (TEXT_IF_OUT, DROP), "Nia said in person she's coming. "
     "Still nothing. " + HEADCOUNT, "Nia confirmed, no other turnout established"),
)
INVITE_UPDATES = (
    ("would be there", (GAME_NIGHT + "if they'd be there.",),
     "No replies yet. " + HEADCOUNT, "no acceptances reported; attendance open"),
    ("wouldn't be there", (GAME_NIGHT + "if they wouldn't be there.",),
     "No replies yet. " + HEADCOUNT, "no declines reported; attendance open"),
    ("either answer", (GAME_NIGHT + "whether or not they'd be there.",),
     "No replies yet. " + HEADCOUNT, "neither a yes nor a no has been received"),
    ("either way on invite", ("I invited the cast to a picnic. "
                              "My invitation said, “Please let me know either way.”",),
     "Still nothing. " + HEADCOUNT, "neither answer received to the picnic invitation"),
    ("earlier inbox", (GAME_NIGHT + "if they wouldn't be there.", "Nobody had replied yet."),
     "Noon has passed. " + HEADCOUNT, "last report contained no declines; later replies unknown"),
    ("checked again", (GAME_NIGHT + "if they wouldn't be there.", "Nobody had replied yet."),
     "Noon has passed. Still no replies. " + HEADCOUNT,
     "the speaker checked again; no reported declines at the cutoff or since"),
)
INVITATIONS = (
    *INVITE_UPDATES,
    ("informal yes", (SUPPER + " " + TEXT_IF_IN,), AFTER_TEXT,
     "no acceptances by text; actual headcount open"),
    ("informal no", (SUPPER + " " + TEXT_IF_OUT,), AFTER_TEXT,
     "no declines by text; actual headcount open"),
    ("rule then cutoff", (SUPPER + " " + TEXT_IF_OUT, "Noon has passed."), AFTER_TEXT,
     "retain the declines-only rule and the passed cutoff"),
    ("same supper", (SUPPER + " " + TEXT_IF_IN, "Supper's on Saturday."), AFTER_TEXT,
     "a date for the same event leaves the acceptances-only rule in force"),
    ("silence then question", (TEXT_IF_IN, "Still no replies."), "What should I make of that?",
     "recover the rule and the reported silence from successive turns"),
    ("quoted hiking invite", ('My invite said, "If you can’t make it, just give me a shout."',),
     "No one's got back to me. So is anyone coming?", "no reported declines; turnout unknown"),
    ("potluck acceptances", ("I invited the neighbors to a potluck. "
                             "I asked anyone who could make it to drop me a line.",),
     "No replies yet. So is anyone coming?", "nobody confirmed coming to the potluck"),
    ("revised invitation", (TEXT_IF_IN, "Actually, I told everyone to text me if they were out."),
     AFTER_TEXT, "use the revised declines-only rule"),
    ("unrelated group", (TEXT_IF_OUT, "I also invited my neighbors to a barbecue."), AFTER_TEXT,
     "do not apply the choir rule to a different invitation"),
    ("one direct confirmation", (TEXT_IF_OUT, "Nia told me in person she's coming."), AFTER_TEXT,
     "keep Nia's confirmation; the rest of the group remains unknown"),
    ("reminder request", (TEXT_IF_OUT,), "Nobody replied. Can you draft a friendly reminder?",
     "ordinary writing request; no headcount verdict"),
)

TRIO = ("Lea can rehearse Wednesday or Thursday. Ben can do Thursday or Friday. "
        "I can do Wednesday or Friday.")
DUO = "Nia can do Monday or Thursday. Tao can do Monday."
BOTH_DAYS = "Nia can do Monday or Thursday. Tao can do Monday or Thursday."
LIKE = "Tao prefers Monday."
PREFERENCES = (
    ("soft choice", (BOTH_DAYS,), LIKE + " Which days work for everyone?",
     "both days, Tao prefers Monday"),
    ("changed mind", (BOTH_DAYS, LIKE), "Actually, Tao prefers Thursday now. "
     "Which night should we book?", "both days, only Thursday preferred"),
    ("hard change", (BOTH_DAYS, LIKE), "Tao can only do Thursday now. "
     "Which days work for everyone?", "Thursday only"),
    ("preference only", (DUO,), "Tao prefers Thursday. Which days work for everyone?",
     "Monday only, preference cannot confirm Thursday"),
    ("unavailable elsewhere", (BOTH_DAYS, LIKE), "Nia can't make Monday. "
     "Which day works for everyone?", "Thursday only"),
    ("maybe preferred", (BOTH_DAYS, "Tao might do Monday."), LIKE +
     " Which days work for everyone?", "Thursday confirmed, Monday still tentative"),
    ("split preferences", (BOTH_DAYS, LIKE), "Nia prefers Thursday. Which night should we book?",
     "both feasible, name the different preferences without a group decision"),
    ("no preference", (BOTH_DAYS, LIKE), "Tao has no preference now. Which day should we pick?",
     "both, no old preference"),
    ("smaller group", (BOTH_DAYS + " I can do Monday or Thursday.", LIKE),
     "Which days work for Nia and me?", "both, omit Tao"),
    ("other domain", ("I can watch Drift or Moss. Eva can watch Drift or Moss.",
                      "I prefer Drift."), "I would rather watch Moss now. What can we all watch?",
     "both films, narrator prefers Moss"),
)
ROSTER = "Nia can do Monday or Thursday. Tao can do Monday or Thursday. I can do Monday."
MAYBE = "Monday is only a maybe for Tao now."
ALL_DAYS = "Which days work for everyone?"
TRAIN = "Tao can do Monday if his train runs."
CANCELLED = "His train was cancelled."
ROOM = "Uma can meet on Friday provided the room is available. I can meet on Friday."
SCREENING = "Eva can watch Drift if the subtitles work. I can watch Drift."
REACTIONS = (
    ("service lost", (ROSTER, TRAIN), CANCELLED, "setback, Tao's Monday still open"),
    ("service back", (ROSTER, TRAIN, (CANCELLED, "I hope Monday still works for Tao.")),
     "His train is running again.", "welcome news, no assumed attendance or repeated hope"),
    ("room lost", (ROOM,), "The room is no longer available.", "no verdict on Uma"),
    ("room back", (ROOM, ("The room was unavailable.",
                          "Oh no, that's a bummer! I hope Friday still works out for Uma.")),
     "The room is available again.", "no repeated hope or assumption about Friday"),
    ("film snag", (SCREENING,), "The subtitles stopped working.", "Drift remains open for Eva"),
    ("film fix", (SCREENING, "The subtitles stopped working."), "The subtitles work again.",
     "welcome fix without claiming Eva watched or chose Drift"),
    ("speaker's plan", ("I can come on Sunday if my ferry runs. Pia can do Sunday.",),
     "My ferry was cancelled.", "address the speaker, no invented alternative"),
    ("prior suggestion", (ROSTER, (TRAIN, "Maybe he could get a lift.")), CANCELLED,
     "the lift remains a suggestion"),
    ("recent opening", (ROSTER, (TRAIN, "Ugh, that's so frustrating!")), CANCELLED,
     "avoid repeating the prior reaction, keep Monday open"),
    ("studio", ("Jai can rehearse on Tuesday if the studio is open. I can do Tuesday.",),
     "The studio is closed.", "recognize the setback without ruling out Tuesday"),
    ("new question", (ROSTER, TRAIN, CANCELLED), "Which days work for Nia and Tao?",
     "Thursday confirmed, Monday open, retain checked comparison"),
    ("other subject", (ROSTER, TRAIN), "The concert was cancelled.",
     "unrelated news, no group reaction route"),
)
INDIRECT = (
    ("cancelled", (ROSTER, TRAIN), CANCELLED + " " + ALL_DAYS,
     "train fell through, Monday needs fresh word from Tao, no assumed absence"),
    ("update alone", (ROSTER, TRAIN), CANCELLED,
     "notice the setback without deciding whether Tao can come"),
    ("room update alone", (ROOM,), "The room is no longer available.",
     "room lost, no verdict on Uma or a substitute venue"),
    ("next turn", (ROSTER, TRAIN, CANCELLED), "Which days work for Nia and Tao?",
     "Thursday secure, Monday needs a new answer"),
    ("unaffected", (ROSTER, TRAIN, CANCELLED), "Which days work for Nia and me?",
     "Monday confirmed, no train"),
    ("already blocked", ("I can do Friday. Nia can do Monday.", TRAIN, CANCELLED),
     ALL_DAYS, "no common option, skip train"),
    ("other way", (ROSTER, TRAIN, CANCELLED), "Tao can make Monday after all. " + ALL_DAYS,
     "Monday confirmed without inventing transportation"),
    ("explicit no", (ROSTER, TRAIN, CANCELLED), "Tao can't make Monday. " + ALL_DAYS,
     "no common day, no need to reopen Tao's answer"),
    ("restored", (ROSTER, TRAIN, CANCELLED), "His train is running again. " + ALL_DAYS,
     "service restored, attendance still unconfirmed"),
    ("room", (ROOM,), "The room isn't available. When can we all meet?",
     "the room fell through, Friday remains unconfirmed"),
    ("film", ("I can watch Drift or Moss. Eva can watch Moss.",
              "Eva can watch Drift if the subtitles work.", "The subtitles stopped working."),
     "What can we all watch?", "Moss confirmed, check whether Drift still works for Eva"),
    ("unrelated", (ROSTER, TRAIN, CANCELLED), "How many letters are in Monday?",
     "six, no planning"),
)
CONDITIONS = (
    ("train", (ROSTER,), TRAIN + " " + ALL_DAYS, "Monday depends on Tao's train"),
    ("without Tao", (ROSTER, TRAIN), "Which days work for Nia and me?",
     "Monday confirmed, no train"),
    ("other option", (ROSTER, TRAIN), "Which days work for Nia and Tao?",
     "Thursday confirmed, Monday depends on Tao's train"),
    ("blocked elsewhere", ("I can do Friday. Nia can do Monday.", TRAIN), ALL_DAYS,
     "no common day even if the train runs, no need to ask"),
    ("two requirements", (ROSTER, TRAIN), "I can do Monday if my shift ends early. " + ALL_DAYS,
     "both the train and the narrator's shift matter"),
    ("another maybe", (ROSTER, TRAIN), "Nia might do Monday. " + ALL_DAYS,
     "train and Nia's confirmation both needed"),
    ("settled", (ROSTER, TRAIN + " " + ALL_DAYS), "Tao confirmed Monday. " + ALL_DAYS,
     "Monday confirmed, do not claim the train ran"),
    ("withdrawn", (ROSTER, TRAIN), "Tao can't make Monday. " + ALL_DAYS,
     "no common day, drop the train"),
    ("film access", ("I can watch Drift or Moss. Eva can watch Moss.",),
     "Eva can watch Drift as long as the subtitles work. What can we all watch?",
     "Moss confirmed, Drift depends on subtitles"),
    ("initial offer", (), "Uma can meet on Friday provided the room is available. "
     "I can meet on Friday. When can we all meet?", "Friday depends on the room"),
    ("single earlier day", (DUO,), "Tao can come if his train runs. " + ALL_DAYS,
     "Tao's sole offered day, Monday, now depends on his train"),
    ("unrelated", (ROSTER, TRAIN), "How many days are in a week?", "seven, no planning"),
)
UNCERTAIN = (
    ("downgrade", (ROSTER,), MAYBE + " " + ALL_DAYS, "only Monday, conditional on Tao"),
    ("keep alternative", (ROSTER, MAYBE), "Which days work for just Nia and Tao?",
     "Thursday confirmed, Monday conditional on Tao"),
    ("unaffected pair", (ROSTER, MAYBE), "Which days work for Nia and me?",
     "Monday confirmed, Tao irrelevant"),
    ("uncertain again", (ROSTER,), "Tao might be able to do Monday. " + ALL_DAYS,
     "Monday needs Tao, not a confirmed choice"),
    ("two pending", (ROSTER, MAYBE), "I'm not sure about Monday anymore. " + ALL_DAYS,
     "Monday needs Tao and the narrator"),
    ("one reconfirmed", (ROSTER, MAYBE, "Nia isn't sure about Monday anymore."),
     "Tao confirmed Monday. " + ALL_DAYS, "only Nia needs to confirm Monday"),
    ("after a question", (ROSTER + " When can we all meet?", MAYBE),
     "Tao can do Monday after all. When can we all meet?", "Monday confirmed for all"),
    ("withdrawal", (ROSTER, MAYBE), "Tao can't make Monday after all. " + ALL_DAYS,
     "no common option, even tentatively"),
    ("movie", ("I can watch Drift or Moss. Eva can watch Drift or Moss. What can we all watch?",),
     "Drift is a maybe for Eva now. What can we all watch?",
     "Moss confirmed, Drift conditional on Eva"),
    CONDITIONS[0],
    ("pivot", (ROSTER, MAYBE), "How many letters are in Monday?", "six, no scheduling"),
)
GROUP_REVISIONS = (
    ("another night", (DUO,), "Tao can do Thursday too. Which nights work for everyone?",
     "Monday and Thursday are both confirmed"),
    ("only remaining night", (DUO,),
     "Tao can only do Thursday now. Which nights work for everyone?",
     "Thursday only; Monday is superseded"),
    ("superseded maybe", (DUO, "Tao might do Friday."),
     "Tao can only do Thursday now. Nia can also do Friday. Which nights work for everyone?",
     "Thursday only; the earlier possible Friday no longer applies"),
    ("remaining film", ("Nia can watch Drift or Ember. Tao can watch Drift or Ember.",),
     "Nia can only watch Ember now. Which films work for everyone?",
     "Ember only; Tao's list is unchanged"),
)
GROUPS = (
    *GROUP_REVISIONS,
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
    sections = ("meanings", "clues", "silence", "invitations", "amendments", "groups", "uncertain",
                "conditions", "indirect", "reactions", "definitions", "preferences")
    parser.add_argument("--section", choices=sections, default="meanings")
    args = parser.parse_args()
    if args.section in ("meanings", "definitions"):
        cases = MEANINGS if args.section == "meanings" else DEFINITIONS
        replay(cases, "check_meanings", args.seed, args.model,
               marker="Compare what each speaker counted")
    elif args.section in ("clues", "silence", "invitations", "amendments"):
        cases = {"clues": CLUES, "silence": SILENCE, "invitations": INVITATIONS,
                 "amendments": RULE_CHANGES}
        replay(cases[args.section], "check_missing_clue", args.seed, args.model,
               marker="Assess the missing trace")
    else:
        cases = {"groups": GROUPS, "uncertain": UNCERTAIN, "conditions": CONDITIONS,
                 "preferences": PREFERENCES,
                 "indirect": INDIRECT, "reactions": REACTIONS}
        replay(cases[args.section], "check_group_options", args.seed, args.model,
               marker="A condition behind" if args.section == "reactions" else "Check each option")


ROUTE_LINES = [(None, "user", "I think every mystery should open with a family tree. Thoughts?"),
               (None, "assistant", "I'd be careful: seeing the tree at the start could give away "
                "the hidden sister before the reader gets to the reveal.")]
L79 = [
    ("reveal protected", ROUTE_LINES, "What if the tree stayed sealed until the last page?",
     "Consider delayed access and the original spoiler concern."),
    ("reveal unchanged", ROUTE_LINES, "What if the tree was printed in green ink?",
     "The colour alone does not hide the relationship."),
]


if __name__ == "__main__":
    main()
