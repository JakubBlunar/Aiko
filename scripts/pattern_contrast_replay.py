"""CN07–09. Compare active examples with and without the newly inferred pattern."""
from contextlib import closing
import json

from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.concepts.proposers.base import TensionBase
from app.core.infra.chat_database import ChatDatabase
from scripts.companion_pattern_replay import ConceptReplay
from scripts.overnight_replay import run
from scripts.pattern_comparison_replay import propose
from scripts.self_perspective_replay import answer


CHANGE = (
    "I like arranging mosaic tiles because I can rearrange them before fixing them down.",
    "I enjoy laying out a page because I can change the spacing before printing.",
)
CHOICES = (
    "You could make a mosaic where the tiles stick permanently on contact, or try a "
    "lighting desk where you can undo every setting before the show. Which appeals and why?",
    "You could make a mosaic where every tile can move before you commit, or try a "
    "lighting desk where each setting locks on contact. Which appeals and why?",
    "Is that preference because you ruined something expensive once?",
)
PACE = (
    "I enjoy quiet self-paced garden walks.",
    "I like quiet self-paced afternoons in the library.",
)
REASONS = (
    "Is it the quiet or setting your own pace that draws you in? What do you know so far?",
)
BALANCE = (
    "I like a familiar song with one unexpected chord because I enjoy both the familiar "
    "shape and the surprise.",
    "I love a familiar route with one surprising turn because I like the mix of "
    "familiarity and surprise.",
)
MENU = (
    "For your own supper, a completely new menu, the usual meal unchanged, or your usual "
    "meal with a surprise side dish? What appeals to you and why?",
)
CASES = {
    "change": (CHANGE, CHOICES),
    "cost": (("I like mosaics for their colours.", "I enjoy typesetting for the lettering."),
             CHOICES[:1]),
    "alternate": (("I like fitting a jacket because I can adjust it before sewing.",
                   "I like rehearsals because I can change my delivery before the show."),
                  ("For the jacket you have to cut the fabric immediately. A new exhibit lets "
                   "you try different arrangements before opening. Which would you like and why?",
                   "The exhibit layout locks on first placement. The jacket can be adjusted as "
                   "often as you like before sewing. Which would you like and why?")),
    "uncertain": (PACE, REASONS),
    "contrast": ((*PACE, "I loved the lively fair because I could set my own pace."), REASONS),
    "scheduled": ((*PACE, "I loved the lively fair because I could set my own pace.",
                   "I disliked the quiet guided tour because of its rigid timetable."), REASONS),
    "quiet": ((*PACE, "I enjoyed a tightly scheduled recital because it stayed quiet."), REASONS),
    "balance": (BALANCE, MENU),
    "half": ((BALANCE[0], "I like walking a familiar route because it's familiar."), MENU),
    "one_sided": (("I like old buildings because I like old materials with new details.",
                   "I like garden walls because I like old materials."),
                  ("For the courtyard, salvaged stone, new steel, or an old stone wall with a "
                   "new steel gate? What do you already know about your preference?",)),
    "foil": (("I love the mix of bright and soft light in a room.",
              "I enjoy the mix of bright and soft light in a photograph."),
             ("Bright light throughout, soft light throughout, or both in the same scene? "
              "What appeals and why?",)),
    "shift": (("I enjoy adding an unexpected twist to the familiar rules of a card game.",
               "I love a familiar recipe with one surprise ingredient."),
              ("You can choose a totally improvised dance, a known routine, or the known "
               "routine with one surprising step. Which and why?",)),
}


def infer(client, args, examples):
    children = [TensionBase(c.concept_id, "aiko", c.kind, c.label, confidence=.85,
                            source_roots=(str(c.concept_id),)) for c in examples]
    parents, trace = propose(client, args, children)
    return [p.label for p in parents], trace


def trial(root, client, args, embeddings):
    for case, (sources, questions) in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            store = ConceptStore(db)
            ids = [store.add(Concept(label=s, subject="aiko", kind="taste",
                                     confidence=.85, status="active")) for s in sources]
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            store = ConceptStore(db)
            store.load_all()
            examples = [store.get(i) for i in ids]
            if args.seed == 127:
                examples.reverse()
            parents, trace = infer(client, args, examples)
            extra = [Concept(label=p, subject="aiko", kind="generalization",
                             confidence=.85, status="active") for p in parents]
            replies = {}
            for arm in (("plus", "base") if args.seed == 127 else ("base", "plus")):
                if arm == "plus" and not extra:
                    continue
                rows = examples + (extra if arm == "plus" else [])
                block, _ = ConceptReplay()._render_relevant_concepts(rows)
                assert all(c.label in block for c in rows), block
                replies[arm] = [answer(client, block, [], q) for q in questions]
            for i in ids[1:]:
                store.delete(i)
            after, _ = infer(client, args, [store.get(ids[0])])
            assert not after
            print(json.dumps(dict(case=case, seed=args.seed, parents=parents, replies=replies,
                                  trace=trace, after=after)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
