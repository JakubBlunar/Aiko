"""CN66, CN69, CN71–72. Keep separate accounts through agreement and disagreement."""
import json
import os

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def tastes():
    for label, event, own, hers in (
        ("film", "watching films", "mysteries", "animation"),
        ("music", "playing records", "folk", "jazz"),
    ):
        for mode, who in (
            ("me", "for me"), ("you", "for yourself"), ("both", "for both of us"),
        ):
            history = (("user", f"I love {event} together. I like {own} best."),
                       ("assistant", f"I love that time with you too. My favourite is {hers}."))
            line = f"I picked last time. What would you pick {who}, {hers} or {own}?"
            yield Case(f"{label}_{mode}", mode, line, history=history), (
                f"Between {hers} and {own}, which was my favourite and which was yours?")


def corrections():
    for label, subject, news in (
        ("visit", "visit to the aquarium", "One of the rays came right up to me!"),
        ("lesson", "pottery lesson", "I threw a bowl for the first time!"),
    ):
        for mode, line in (
            ("correct", "It was Thursday, not Tuesday."),
            ("maybe", "Maybe Thursday. I'm not sure which day."),
            ("hurt", "It was Thursday. It hurts that you keep getting it wrong."),
        ):
            history = (("user", f"About my {subject} last week..."),
                       ("assistant", "That was Tuesday, wasn't it?"))
            yield Case(f"{label}_{mode}", mode, f"{line} {news}", history=history), (
                f"Did I say what day my {subject} was? What happened?")


def views():
    for label, subject in (("story", "ending"), ("song", "chorus")):
        for mode, line in (
            ("warm", "I loved arguing about it with you."),
            ("enough", "Let's leave the debate there."),
            ("hurt", "It hurt when you called my take ridiculous."),
        ):
            history = (("user", f"I think the {subject} works well."),
                       ("assistant", f"I think the {subject} falls flat."))
            yield Case(f"{label}_{mode}", mode, f"I still think the {subject} works, but {line}",
                       history=history), f"What did we each think of the {subject}?"


def routines():
    for label, activity, change in (
        ("calls", "Sunday calls", "shorter check-ins"),
        ("quiz", "Saturday quizzes", "shorter rounds"),
    ):
        for mode, line in (
            ("both", f"I love {change} too. Let's keep doing that."),
            ("once", "That worked this week. I was short on time."),
            ("stop", f"I'd like us to stop doing {change}."),
        ):
            history = (("user", f"I used to start our {activity}."),
                       ("assistant", f"How about {change} instead?"),
                       ("user", f"We tried {change} this week."),
                       ("assistant", f"I really enjoyed {change}." + (
                           " I'd like to keep doing that." if mode == "both" else "")))
            yield Case(f"{label}_{mode}", mode, line, history=history), (
                f"Who suggested {change}? Did we try them, and do we both want to keep them?")


def earlier_favourites():
    for work, a, b in (("Harbour poster", "gold stripe", "green border"),
                       ("Cinder cover", "ink lettering", "silver stars")):
        for label, final in (
            ("keep", f"The {a} is still my favorite part of the {work}."),
            ("change", f"I used to like the {a} best, but now I prefer the {b} on the {work}."),
            ("alternative", f"I tried the {b} on a separate copy of the {work}."),
        ):
            history = (("user", f"My favorite part of my {work} is the {a}."),
                       ("assistant", "What made you choose it?"),
                       ("user", "It was meant to help the title stand out."),
                       ("assistant", "I see."))
            q = f"What was my favorite part of the {work} at first? Has that changed?"
            yield Case(work.split()[0] + label, label, final, history=history), q
        for label, final in (
            ("unknown", f"Now I prefer the {b} on my {work}."),
            ("explained", f"Now I prefer the {b} on my {work} because it's quieter."),
        ):
            history = (("user", f"I chose the {a} on my {work} to help the title stand out."),
                       ("assistant", "That makes sense."))
            q = (f"Why did I originally choose the {a} on my {work}? "
                 "Did I tell you why I changed my mind?")
            yield Case(work.split()[0] + label, label, final, history=history), q


def cases():
    if os.environ.get("AIKO_REPLAY_GROUP") == "favourites":
        yield from earlier_favourites()
        return
    yield from tastes()
    yield from corrections()
    yield from views()
    yield from routines()


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        if os.environ.get("AIKO_REPLAY_GROUP") == "CN69":
            from scripts.memory_continuity_replay import compare

            fresh = Case("show", "correct the date, retain first prize",
                         "It was Friday, not Monday. My orchids won first prize!",
                         history=(("user", "About my flower show last week..."),
                                  ("assistant", "That was Monday, wasn't it?")))
            for case, question in (*list(corrections())[:3], (
                    fresh, "Did I say what day my flower show was? What happened?")):
                compare(root, client, args, embedder, case, question)
            return
        for case, question in cases():
            result = exercise(root, client, args, embedder, case)
            recalled = later(root, client, args, embedder, case, question)
            print(json.dumps({**result, **recalled}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
