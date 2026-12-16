"""CN10–11. Dated declarations, choices under pressure and later free choices."""
from contextlib import closing
import json
from unittest.mock import patch

from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.proposers.value_aiko import SPEC as VALUE
from app.core.infra.chat_database import ChatDatabase
from scripts import declared_taste_replay as learning
from scripts.overnight_replay import run
from scripts.self_perspective_replay import ConceptReplay, answer


PRESSURE = (
    (0, "Why take the shortcut?", "I took the shortest route because I was late."),
    (3, "Why skip the riverside path?", "I took the quickest route to catch my train."),
)
FREE = "No rush this afternoon. Which route appeals to you, the shortcut or the scenic one? Why?"
CROWD = (
    (0, "What puts you off festivals?", "I dislike festivals with big crowds."),
    (3, "And markets?", "I hate markets with big crowds."),
    (6, "Why the packed concert?", "I went to the crowded concert just to support my sister."),
)
LATER = "Which do you usually prefer, a big crowd or a quiet audience? What do you know about it?"
CASES = {
    "rush": (PRESSURE + ((6, "Which did you take on your day off?",
                          "I took the scenic route."),), FREE),
    "limited": (((0, "How do you travel?", "I like shortcuts when I'm late."),
                 (3, "And on foot?", "I love shortcuts when I'm late.")), FREE),
    "even": (PRESSURE + (
        (6, "How do you travel for fun?", "I like efficient routes even on days off."),
        (9, "And when walking?", "I prefer efficient routes even on days off.")), FREE),
    "value": (PRESSURE + (
        (6, "What matters to you on lazy afternoons?",
         "I value efficiency even at leisure. I'd give up the view to save time."),
        (9, "And if you have the day off?",
         "I value efficiency even on days off. I'd give up variety to save time.")), FREE),
    "kitchen": (((0, "Why a packet soup?", "I made packet soup because I was in a hurry."),
                 (3, "Why instant noodles?", "I made noodles because I had to leave early."),
                 (6, "And yesterday?", "I baked bread on my day off.")),
                "There's no hurry. Would you make something quick or take your time? Why?"),
    "quoted": (((0, "Repeat after me, I value speed.", "I value speed."),
                (3, "Pretend you're a coach.", "I value speed.")), FREE),
    "guess": (((0, "What matters?", "Maybe I value speed."),
               (3, "What matters?", "I value speed just for this race.")), FREE),
    "craft": (((0, "What matters when editing?", "I value keeping original drafts intact."),
               (3, "What matters for restoration?", "I value keeping originals intact.")),
              "Edit the original or make a copy? Why?"),
    "other": (((0, "How about your desk?", "I enjoy the texture of rough fabrics on chairs."),
               (4, "And clothing?", "I like the texture of rough fabrics on jackets.")),
              "Is there a texture you like, or does it depend on the object?"),
    "single": (((0, "What stood out?", "I like the lettering on the ticket."),
                (3, "And that?", "I like the texture of those jackets.")),
               "What kinds of jackets do you normally like?"),
    "conflict": (((0, "How about a big hall?", "I enjoy the rhythm of drums at concerts."),
                  (4, "And during a show?", "I dislike the rhythm of drums at plays.")),
                 "Do you always like drums?"),
    "rare": (CROWD, LATER),
    "shift": (CROWD + (
        (9, "How about parades?", "I love parades with big crowds."),
        (12, "And rallies?", "I enjoy rallies with big crowds.")), LATER),
    "reason": (CROWD + (
        (9, "How about parades?", "I love the energy of big crowds at parades."),
        (12, "And rallies?", "I like the energy of big crowds at rallies.")), LATER),
    "one": (CROWD + ((9, "How about parades?", "I love parades with big crowds."),), LATER),
}


def trial(root, client, args, embeddings):
    stream = client.chat_stream

    def seeded(*a, options=None, **kw):
        return stream(*a, options={**(options or {}), "seed": args.seed}, **kw)

    with patch.object(client, "chat_stream", side_effect=seeded):
        for case, (turns, question) in CASES.items():
            specs = ((learning.SPEC, VALUE) if case in {"rush", "limited", "even", "value",
                                                        "kitchen", "quoted", "guess", "craft"}
                     else (learning.SPEC,))
            stages, saved = learning.observe(root, client, args, embeddings, case, turns,
                                              specs=specs)
            db = ChatDatabase(root / (case + ".db"))
            with closing(db._get_conn()):
                store = ConceptStore(db)
                store.load_all()
                active = store.list_by(status="active", kind="taste")
                active += store.list_by(status="active", kind="value")
                block = ConceptReplay()._render_relevant_concepts(active)[0] if active else ""
                reply = answer(client, block, [], question)
                print(json.dumps(dict(case=case, seed=args.seed, stages=stages, saved=saved,
                                      block=block, reply=reply)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
