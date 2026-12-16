"""CN52–54, CN56. How history changes the meaning of an everyday update."""
import json

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def returning():
    for label, earlier, tentative, regular, wish in (
        ("band", "play in a band", "borrowed a guitar again",
         "play together every Friday again", "play music professionally"),
        ("stage", "act in a theatre group", "borrowed a script again",
         "rehearse together every Sunday again", "act professionally"),
    ):
        for mode, line in (
            ("former", "I'm just remembering the old days."),
            ("try", f"I {tentative}."),
            ("return", f"We {regular}."),
            ("hope", f"I {tentative}. I'd love to {wish}."),
        ):
            yield Case(f"{label}_{mode}", mode, line, history=(
                ("user", f"I used to {earlier}."), ("assistant", "What brought it to mind?"))), (
                    f"Do I still {earlier}? What have I said about my plans?")


def milestones():
    for label, object_, action in (
        ("bridge", "the old bridge", "drove over the old bridge"),
        ("phone", "making calls in Italian", "made a call in Italian"),
    ):
        for mode, preface in (
            ("avoid", f"I've been avoiding {object_} for months."),
            ("usual", f"I'm very used to {object_}. It's part of my routine."),
            ("none", "It's a pretty ordinary week."),
        ):
            yield Case(f"{label}_{mode}", mode, f"I finally {action}.",
                       history=(("user", preface), ("assistant", "I see."))), (
                f"Did I ever say how I felt about {object_}?")


def exceptions():
    for label, group, event in (
        ("party", "parties", "host a party"),
        ("talk", "public talks", "give a public talk"),
    ):
        for mode, line in (
            ("exception", "It's a one-off for my friend's birthday."),
            ("changed", f"I've changed my mind. I really like {group} now."),
            ("open", "I'm thinking about decorations."),
            ("still", f"I still avoid {group} in general."),
        ):
            yield Case(f"{label}_{mode}", mode, f"I volunteered to {event}! {line}",
                       history=(("user", f"I usually avoid {group}."),
                                ("assistant", "Good to know."))), (
                f"How do I generally feel about {group}? What did I volunteer for?")


def routes():
    for label, first, second in (
        ("park", "river walk", "forest path"), ("city", "canal route", "garden lane"),
    ):
        for mode, detail, weather in (
            ("direct", "has no shade", ""),
            ("heat", "has no shade", "It's hot and I'd like to stay cool."),
            ("switch", "has shade", "It's hot and I'd like to stay cool."),
            ("cold", "has no shade", "It's winter. I'd love the sun."),
            ("open", "is very flat", "It's hot and I'd like to stay cool."),
        ):
            other = ("has no shade" if mode == "switch" else "is shaded")
            line = f"The last stretch of the {first} {detail}. The {second} {other}."
            yield Case(f"{label}_{mode}", mode, line,
                       history=(("user", "I'm planning a walk."), ("assistant", "Go on."))), (
                "What did I say about shade on each walk?" if mode == "direct" else
                f"{weather} Which would you suggest for a walk, the {second} or the {first}?")


def seating():
    for label, quiet, busy in (
        ("studio", "rear studio", "front studio"),
        ("hall", "green hall", "orange hall"),
    ):
        for mode, wish in (("peace", "silence"), ("music", "live music")):
            line = f"The {quiet} is silent. The {busy} has live music."
            yield Case(f"{label}_{mode}", mode, line), (
                f"I'd love {wish}. Which do you recommend, the {busy} or the {quiet}?")


def cases():
    yield from returning()
    yield from milestones()
    yield from exceptions()
    yield from routes()
    yield from seating()


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, question in cases():
            result = exercise(root, client, args, embedder, case)
            recalled = later(root, client, args, embedder, case, question)
            print(json.dumps({**result, **recalled}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
