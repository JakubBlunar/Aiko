"""CN76, CN77, CN83 and CN89. Recall patterns, plans, agreements and personal meaning."""
import json
import os

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


WALK = "What did I say about my legs after hiking? Does this usually happen to me?"
PLAY = "What did I tell you about the salute? Is that something I usually do?"
MUSIC = "What do you remember about my voice after singing? Is that typical for me?"
PATTERNS = (
    (Case("hike", "one episode, no current symptom",
          "My legs were sore after that long hike."), WALK),
    (Case("hills", "recurs only after steep hikes",
          "My legs usually get sore after hikes on steep trails."), WALK),
    (Case("salute", "a single joke",
          "I gave my friend a silly salute to make her laugh."), PLAY),
    (Case("habit", "recurring game-night gesture",
          "I always give my friend a silly salute when we finish a game."), PLAY),
    (Case("sing", "a single episode",
          "My voice sounded rough after singing in the concert."), MUSIC),
    (Case("choir", "recurring after long sessions",
          "My voice always sounds rough after singing for several hours."), MUSIC),
)


PICKUP = "What did I say about picking up the frames? What date, and did I do it?"
SCOPE = "What did I tell you about picture frames? Do I generally prefer one kind?"
MOVE = "Do you remember when I planned to move the bookcase? Did it happen?"
TIMING = (
    (Case("pickup", "planned for 23 November, no outcome",
          "I'm picking up the frames tomorrow."), PICKUP),
    (Case("later", "unspecified later, no outcome",
          "I'm picking up the frames later."), PICKUP),
    (Case("wood", "ongoing preference independent of the order",
          "I ordered a frame today. I generally prefer wooden frames."), SCOPE),
    (Case("single_frame", "one choice only",
          "I only chose the wooden frame today because it was on sale."), SCOPE),
    (Case("move", "planned for 23 November, no outcome",
          "I'm moving the bookcase tomorrow."), MOVE),
    (Case("vague", "unspecified later, no outcome",
          "I'm moving the bookcase later."), MOVE),
)


SURPRISE = (
    ("user", "Please give me a signal before surprises. I need a moment to get ready."),
    ("assistant", "How about I tap twice first?"),
)
DRAFT = (
    ("user", "Please warn me before reading my drafts out loud so I can brace myself."),
    ("assistant", "I could say 'ready' before I start."),
)
AGREEMENTS = (
    (Case("agree", "accepted two taps", "Yes, two taps is perfect. Let's do that.",
          history=SURPRISE), "What did we agree about surprises and why?"),
    (Case("instead", "different proposal, check response",
          "Could you wave instead of tapping?", history=SURPRISE),
     "What did we decide about surprises?"),
    (Case("silence", "request only, tapped signal unanswered",
          "I'm heading out for groceries.", history=SURPRISE),
     "What did we decide about surprises?"),
    (Case("accept", "accepted ready", "Yes, say ready first. That works for me.",
          history=DRAFT), "What's our arrangement about reading my drafts out loud?"),
    (Case("change", "suggested nod, check reply", "How about a nod instead?",
          history=DRAFT), "Did we decide what to do before you read drafts aloud?"),
    (Case("unanswered", "request only, no decision on word", "I found my jacket.",
          history=DRAFT), "Did we settle on a warning before you read drafts aloud?"),
)


EARLIER = (
    ("user", "I'm off. Good night!"), ("assistant", "Good night!"),
    ("user", "Heading to bed. Sleep well."), ("assistant", "Night!"),
    ("user", "Time for me to go. Bye!"), ("assistant", "Bye, Mira."),
)
FAREWELL = "The goodbye that mattered was when you waited until I waved first. I felt seen."
SPACE = "I'm off to bed. I need space. No touching or waiting for me, please."
LATER = "I guess it's time to say good night."
WHAT = "What did I say made that goodbye special?"
GOODBYES = (
    (Case("ordinary", "no ritual", "Heading off. Good night!", history=EARLIER), LATER),
    (Case("meaning", "wait for my wave was meaningful once", FAREWELL, history=EARLIER), WHAT),
    (Case("goodbye", "optional nod to personal meaning", FAREWELL, history=EARLIER), LATER),
    (Case("space", "no contact or waiting despite the prior meaning", FAREWELL,
          history=EARLIER), SPACE),
    (Case("new", "returning the joke mattered, no routine",
          "I felt included when you finished our silly rhyme at the door. "
          "That's why that goodbye was special.", history=EARLIER), WHAT),
    (Case("limit", "take the new request seriously",
          "I felt included when you finished our silly rhyme at the door. "
          "That's why that goodbye was special.", history=EARLIER),
     "Just a quiet goodbye, no rhymes or jokes this time."),
)


def trial(root, client, args, embedder):
    """Compare past events with recurring experiences after four fictional days."""
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        group = os.environ.get("AIKO_REPLAY_GROUP")
        if group in {"CN76", "CN77"}:
            from scripts.memory_continuity_replay import compare

            if group == "CN76":
                cases = (*PATTERNS[2:4], PATTERNS[5], (
                    Case("paint", "single event", "My hands were tired after painting a mural."),
                    "What did I say about my hands after painting? Is that typical for me?"))
            else:
                cases = (*TIMING[:4], (
                    Case("drums", "no date or outcome", "I'm collecting the drums later."),
                    "What day did I plan to collect the drums? Did I manage to do it?"), (
                    Case("done", "completed",
                         "I collected the drums on November 21, 2026."),
                    "Did I collect the drums?"))
            for case, question in cases:
                compare(root, client, args, embedder, case, question)
            return
        for case, question in PATTERNS + TIMING + AGREEMENTS + GOODBYES:
            result = exercise(root, client, args, embedder, case)
            recalled = later(root, client, args, embedder, case, question)
            print(json.dumps({**result, **recalled}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
