"""CN47. Pair answers to identical turns with and without a single relevant memory."""
import json

from app.core.concepts.concept_store import Concept
from scripts.companion_pattern_replay import ConceptReplay
from scripts.overnight_replay import run
from scripts.self_perspective_replay import answer


CASES = (
    ("music", "Robin once froze during a piano recital and later felt proud of going back.",
     "I just played the whole piano recital without a single stumble! Listen to that applause!",
     "The piano recital starts at 7 and lasts two hours. Just the finish time, please.",
     "I'm thinking about how far I've come at the piano. What stands out to you?"),
    ("studio", "Robin nearly gave up pottery after three bowls cracked, then tried again.",
     "They put my blue bowl in the front window of the pottery exhibition! I'm so excited!",
     "I have four blue bowls and three red ones for the pottery exhibition. Just the total?",
     "Thinking about pottery, what do you remember about how I got here?"),
)


def trial(root, client, args, embeddings):
    for case, memory, *turns in CASES:
        row = Concept(label=memory, subject="user", kind="trait", status="active")
        block, _ = ConceptReplay()._render_relevant_concepts([row])
        for i, question in enumerate(turns):
            for show in ((True, False) if args.seed == 71 else (False, True)):
                reply = answer(client, block if show else "", [], question)
                print(json.dumps(dict(case=case, seed=args.seed, index=i, show=show,
                                      question=question, answer=reply)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
