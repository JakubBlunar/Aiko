"""CN76. Recall one-off gestures and recurring patterns."""
import json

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


def trial(root, client, args, embedder):
    """Compare past events with recurring experiences after four fictional days."""
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, question in PATTERNS:
            result = exercise(root, client, args, embedder, case)
            recalled = later(root, client, args, embedder, case, question)
            print(json.dumps({**result, **recalled}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
