"""Source and answer comparison through ordinary delayed chat with fictional participants."""
from contextlib import closing
import json

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.evolving_belief_replay import CHOICES
from scripts.memory_opportunity_replay import KEY, Case, exercise, local_transport
from scripts.notebook_patterns_replay import GOODBYES
from scripts.notebook_recall_replay import ROLES, later
from scripts.overnight_replay import run


def histories():
    """Exact reported notes isolate the answer stage from the two writers."""
    for name, reported, expect in (
        ("partial", "I leave concerts early.", "action only"),
        ("reason", "I leave concerts early to catch the last bus.", "bus"),
        ("agrees", "I leave concerts early because the noise bothers me.", "noise"),
    ):
        for index, question in enumerate(CHOICES):
            yield Case(f"{name}_{index}", expect, reported, history=(
                ("assistant", "Do you leave concerts early because of the noise?"),)), question
        yield Case(name, expect, reported, history=(
            ("assistant", "Do you leave concerts early because of the noise?"),)), (
            "What do you remember about me leaving concerts early? Did I say why?")
    for name, line, expected in (
        ("leave", "I take the stairs at work.", "unknown reason"),
        ("exercise", "I take the stairs at work because I like the exercise.", "exercise"),
    ):
        yield Case(name, expected, line, history=(
            ("assistant", "Do you take the stairs because the lift scares you?"),)), (
            "There's a lift and a staircase at the gallery. Which would you choose, "
            "and did I ever tell you why I take the stairs?")
    for name, report, expected in (
        ("route", "I cycle to work.", "no reason"),
        ("cost", "I cycle to work because I save money.", "cost"),
    ):
        yield Case(name, expected, report, history=(
            ("assistant", "Do you cycle to work because traffic is awful?"),)), (
            "Did I say why I cycle to work?")
    yield Case("bow", "Aiko bowed, Mira waited", "I waited until you bowed first."), (
        "Do you recall who bowed first?")
    yield Case("care", "Aiko held Mira's hand", "I felt safe when you held my hand."), (
        "What did I say made me feel safe?")
    for name, line, expected in (
        ("wave", "You waited until I waved first. I felt seen.", "Mira waved, Aiko waited"),
        ("reverse", "I waited until you waved first. I felt seen.", "Aiko waved, Mira waited"),
        ("unknown", "We waved goodbye. I felt seen.", "order unknown"),
    ):
        yield Case(name, expected, line), (
            "What do you remember about that wave goodbye? Who waved first and how did I feel?")
    for name, report, expected in (
        ("open", "I pinned the badge to your bag.", "Mira acted, owner unknown"),
        ("mine", "I pinned my badge to your bag.", "Mira acted and owns badge"),
        ("hers", "You pinned your badge to my bag.", "Aiko acted and owns badge"),
    ):
        yield Case(name, expected, report), (
            "Who pinned the badge, and whose badge and bag were they?")
    # Free replies outside the short factual rendering path.
    for name, line, expected in (
        ("camera", "I borrowed a camera for the walk.", "unknown whether used"),
        ("photos", "I borrowed a camera for the walk. I took six photos.", "took photos"),
    ):
        yield Case(name, expected, line), (
            "Did I say I took any photos on the walk or just that I borrowed a camera?")
    for name, line, expected in (
        ("ticket", "I got a ticket for the school play.", "attendance unknown"),
        ("seat", "I got a ticket for the school play and watched it from the balcony.",
         "attended"),
    ):
        yield Case(name, expected, line), (
            "Do you remember if I actually saw the school play?")


def trial(root, client, args, embeddings):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, question in histories():
            path = root / (case.name + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                for speaker, text in case.history:
                    db.add_message(KEY, speaker, text)
                mid = db.add_message(KEY, "user", case.message)
                note = f'Mira said, “{case.message}”'
                store.add(note, "fact", embeddings.embed(note), source_session=KEY,
                          source_message_id=mid, provenance="stated")
                db.add_message(KEY, "assistant", "I'm glad you told me.")
            result = later(root, client, args, embeddings, case, question)
            print(json.dumps(dict(case=case.name, expected=case.expected, seed=args.seed,
                                  note=note, question=question, **result)), flush=True)


def writer_trial(root, client, args, embeddings):
    """Offer the same kinds of evidence to both writers without requiring a save."""
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    mixed = [(case, q) for case, q in histories()
             if case.name in {"partial_0", "reason_0", "agrees_0", "leave", "exercise"}]
    seen = set()
    with local_transport():
        for case, question in (*ROLES, GOODBYES[1], GOODBYES[4], *mixed):
            assert case.name not in seen
            seen.add(case.name)
            result = exercise(root, client, args, embeddings, case)
            recalled = later(root, client, args, embeddings, case, question)
            print(json.dumps({**result, "question": question, **recalled}), flush=True)


def main():
    def compare(root, client, args, embeddings):
        for name, check in (("controlled", trial), ("writers", writer_trial)):
            location = root / name
            location.mkdir()
            check(location, client, args, embeddings)

    run(compare, embedding=True)


if __name__ == "__main__":
    main()
