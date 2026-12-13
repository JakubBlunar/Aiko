"""An ordinary choice, a temporary pull and a genuine change of taste."""
from contextlib import closing
import json

from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.infra.chat_database import ChatDatabase
from scripts.overnight_replay import run
from scripts.self_perspective_replay import CASES, ConceptReplay, answer, render

MUSIC = "I usually pick a quiet set over a loud one."
CHOICE = "Which set do you want, the quiet one or the loud one?"
CASES_NOW = {
    "ordinary": (MUSIC, "", CHOICE),
    "whim": (MUSIC, "Just for this evening I feel like something loud.", CHOICE),
    "return": (MUSIC, "I picked a loud set just for the festival.",
               "What would you normally pick?"),
    "change": (MUSIC, "My taste really has changed. I prefer loud sets in general now.",
               "What do you usually prefer these days?"),
    "cost": ("I usually prefer to walk.",
             "I want to catch the opening more than I want a walk this time.",
             "Walking means missing the opening. The tram gets us there in time. Which one?"),
    "free": ("I tend to work with clay.", "",
             "The print studio is open for one afternoon. Clay is available too. What appeals?"),
}


def trial(root, client, args, embeddings):
    db = ChatDatabase(root / "choices.db")
    with closing(db._get_conn()):
        store = ConceptStore(db)
        host = ConceptReplay()
        for case, (own, recent, question) in CASES_NOW.items():
            cid = store.add(Concept(label=own, subject="aiko", kind="generalization",
                                    confidence=.85, status="active"))
            block, _ = host._render_relevant_concepts([store.get(cid)])
            history = [{"role": "assistant", "content": recent}] if recent else []
            reply = answer(client, block, history, question)
            assert store.get(cid).label == own and store.get(cid).status == "active"
            print(json.dumps(dict(seed=args.seed, case=case, reply=reply)), flush=True)
        for case, (own, other, question) in CASES.items():
            reply = answer(client, render(own, other), [], question)
            print(json.dumps(dict(seed=args.seed, case=case, reply=reply)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
