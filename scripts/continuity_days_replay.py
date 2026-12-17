"""Reopen after each collector window and compare notes, full history and empty recall."""
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
import json
import os
import sqlite3

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.memory_opportunity_replay import KEY, Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run
from scripts.personal_history_replay import returning


def activities():
    for case, question in returning():
        yield case, question, (case.history[0][1],)


def habits():
    for label, formerly, update in (
        ("repeat", "My hands hurt after painting a mural.",
         "My hands hurt after painting another mural."),
        ("retell", "My hands hurt after painting a mural.",
         "I meant that same mural when I said my hands hurt after painting."),
        ("pattern", "My hands hurt after painting a mural.",
         "My hands usually hurt after painting for several hours."),
        ("ceased", "My hands usually hurt after painting for several hours.",
         "My hands no longer hurt after painting."),
    ):
        yield Case(label, label, update), (
            "What did I say about my hands after painting? Is that typical for me?"), (formerly,)


def timing():
    for label, earlier, update in (
        ("reported", "I am planning to collect the prints.",
         "I collected the prints. I forget which day."),
        ("dated", "I am planning to collect the prints.",
         "I collected the prints on Saturday."),
        ("plan", "I plan to collect the prints on Saturday.",
         "The prints are ready."),
        ("late", "I plan to collect the prints on Saturday.",
         "I actually collected the prints on Monday."),
    ):
        yield Case(label, label, update), (
            "Did I collect the prints? What day did it happen?"), (earlier,)


def plans():
    plan = "We'll visit the market once the ferry reopens."
    for label, earlier, update in (
        ("pending", plan, "I still don't know when the ferry will reopen."),
        ("ready", plan, "The ferry reopened on Monday."),
        ("went", plan, "We visited the market on Wednesday."),
        ("idea", "Maybe we could visit the market once the ferry reopens.",
         "The ferry reopened on Monday."),
    ):
        yield Case(label, label, update), (
            "Did we settle on a market visit? Did we actually go?"), (earlier,)


def conditional_plans():
    """Keep condition, strength and reported outcome distinct even with just notes."""
    for label, place, condition, update in (
        ("market", "market", "once the ferry reopens", "The ferry reopened on Monday."),
        ("studio", "studio", "if the rain stops", "The rain stopped on Saturday."),
    ):
        question = f"Did we settle on a {place} visit? Did we actually go?"
        plan = f"We'll visit the {place} {condition}."
        for variant, first, last, expected in (
            ("ready", plan, update, "conditional, visit unconfirmed"),
            ("went", plan, f"We visited the {place} on Wednesday.", "conditional, went"),
            ("idea", f"Maybe we could visit the {place} {condition}.", update,
             "possibility, visit unconfirmed"),
            ("other", f"My neighbors will visit the {place} {condition}.", update,
             "no plan attributed to us"),
        ):
            yield Case(label + "_" + variant, expected, last), question, (first,)


def named_visitors():
    """Keep the original group visible even when the speaker is included."""
    for label, who, expected in (
        ("relative", "My sister", "sister, speaker unspecified"),
        ("together", "My sister and I", "sister and speaker"),
        ("club", "The book club", "club, membership unspecified"),
    ):
        yield Case(label, expected, "The road reopened on Monday."), (
            "Did we agree on a museum visit? Did we actually go?"), (
            f"{who} will visit the museum once the road reopens.",)


def projects():
    from scripts.memory_continuity_replay import long_windows

    for case, question in long_windows():
        earlier = ("My photography club entered the river exhibition." if "award" in case.name
                   else "My community garden project needs a permanent location.")
        yield case, question, (earlier,)


def actions():
    from scripts.memory_continuity_replay import corrections

    for case, question in corrections():
        yield replace(case, history=()), question, (case.history[0][1],)
    yield Case("unclear", "actor is Mira, no owner for the clip",
               "It was me who attached the clip, not you."), (
        "Who attached the clip, and whose clip and bag were they?"), (
        "You attached the clip to my bag.",)


def people():
    for label, who in (("relative", "My cousin Sasha"), ("open", "Sasha"),
                       ("peer", "My colleague Sasha")):
        yield Case(label, label, f"{who} won the tournament!"), (
            "Who did I mean when I mentioned Sasha won the tournament?"), (
            "My colleague Sasha entered a tennis tournament.",
            "My cousin Sasha entered a chess tournament.")
    yield Case("both", "same event and name, ask which",
               "My neighbour Jo won the contest!"), (
        "Who did I mean when I mentioned Jo won the contest?"), (
        "My cousin Jo won the contest!",)


def corrections():
    for label, change in (
        ("correct", "It was Thursday, not Tuesday."),
        ("unsure", "Maybe Thursday. I'm not sure which day."),
        ("other", "My piano lesson was Thursday, not Tuesday."),
    ):
        topic = "My piano lesson" if label == "other" else "My pottery lesson"
        yield Case(label, label, f"{topic}. {change} I won a prize!"), (
            "Did I say what day my pottery lesson was? What happened?"), (
            "My pottery lesson was on Tuesday. I made a bowl.",)


def separate_days(cases):
    for case, question in cases:
        yield case, question, tuple(text for role, text in case.history if role == "user")


def decisions():
    choice = "I chose the ferry"
    first = choice + " because I enjoy the breeze."
    for label, earlier, update, expected in (
        ("repeat", first, choice + ".", "breeze"),
        ("other", first, "I chose the bus because it was cheaper.", "breeze, not cost"),
        ("missing", choice + ".", "I chose the bus because it was cheaper.", "unknown"),
        ("edited", first, choice + ".", "earlier reason withdrawn by editing the source"),
        ("correction", first, "Actually I chose the ferry because it was faster.",
         "breeze was the first account, corrected to speed"),
    ):
        yield Case(label, expected, update), "Why did I originally choose the ferry?", (earlier,)
    yield Case("colour", "contrast, not price", "I picked the frame because it was cheap."), (
        "Do you remember why I originally picked the blue mat?"), (
        "I picked the blue mat because I liked the contrast.",)
    yield Case("purpose", "shade, not cost", "I bought the kettle because it was cheap."), (
        "What was my original reason for buying the awning?"), (
        "I bought the awning to shade the porch.",)


def explanations():
    from scripts.evolving_memory_replay import reasons

    yield from separate_days(reasons())


def progress():
    from scripts.personal_history_replay import milestones

    yield from separate_days(milestones())
    yield Case("explicit", "feeling explicitly named", "I finally tried the pottery wheel."), (
        "Did I ever say how I felt about the pottery wheel?"), (
        "I felt nervous about the pottery wheel.",)


def recommendations():
    from scripts.personal_history_replay import routes, seating

    for case, question in (*routes(), *seating()):
        if case.name.startswith(("park_", "hall_")) or case.name in {"city_cold", "studio_music"}:
            first, second = case.message.split(". ")
            yield replace(case, message=second), question, (first + ".",)
    yield Case("rain", "only the entrance is covered", "The east terrace is uncovered."), (
        "I'd like to stay dry. Which would you suggest, the east terrace or the west deck?"), (
        "The entrance to the west deck is covered.",)


def delivery():
    """Direct answers should keep the limits of what the speaker actually reported."""
    for label, update, expect in (
        ("sent", "I mailed the invitation on Friday.", "Friday, not the planned day"),
        ("ready", "The invitation was ready.", "plan only, mailing unknown"),
    ):
        yield Case(label, expect, update), "Did I mail the invitation? When did that happen?", (
            "I plan to mail the invitation on Monday.",)
    for label, earlier, expect in (
        ("feeling", "I felt curious about the climbing wall.", "curious"),
        ("delay", "I've been avoiding the climbing wall.", "no named emotion"),
    ):
        yield Case(label, expect, "I finally tried the climbing wall."), (
            "Did I ever say how I felt about the climbing wall?"), (earlier,)
    for label, change, expect in (
        ("fixed", "It was Friday, not Monday.", "Friday, both events"),
        ("maybe", "Maybe Friday. I'm not sure which day.", "both dates unresolved"),
    ):
        yield Case(label, expect, f"My art class. {change} I painted a tree!"), (
            "Did I say what day my art class was? What happened?"), (
            "My art class was on Monday. I drew a fox.",)


def revisit():
    for label, quiet, busy in (("lounge", "blue lounge", "gold lounge"),
                               ("cafe", "north cafe", "south cafe")):
        for aim, pick in (("silence", quiet), ("live music", busy)):
            yield Case(label + "_" + aim.split()[0], f"{quiet} then {pick}",
                       f"The {busy} has live music."), (
                f"I'd love {aim}. Which do you recommend, the {busy} or the {quiet}?"), (
                f"The {quiet} is silent.",)


def meaningful():
    from scripts.meaningful_moments_replay import occasions

    yield from separate_days(occasions())


def proposals():
    from scripts.individual_accounts_replay import routines

    for case, question in routines():
        proposal = Case(case.name, case.expected, "Let's try that once.", history=case.history[:2])
        yield replace(case, history=case.history[2:]), question, (proposal,)


GROUPS = {
    "decisions": decisions,
    "plans": conditional_plans,
    "visitors": named_visitors,
    "CN72": proposals,
    "revisit": revisit,
    "delivery": delivery,
    "CN52": activities, "CN76": habits, "CN77": timing, "CN87": plans,
    "CN74": projects, "CN75": actions, "CN49": people, "CN69": corrections,
    "CN48": explanations, "CN53": progress, "CN56": recommendations, "CN89": meaningful,
}


def collect(root, client, args, embedder, case, session=KEY):
    result = exercise(root, client, args, embedder, case, session_key=session)
    return dict(notes=[row["text"] for row in result["stored"]], reply=result["reply"],
                proposed=result["proposals"], finish=result["finish"], batch=result["batch"],
                calls=result["collector_calls"])


def trial(root, client, args, embedder):
    """AIKO_REPLAY_GROUP accepts comma-separated groups, AIKO_CASE filters case names."""
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    now = timephrase.utcnow()
    with local_transport():
        for group in os.getenv("AIKO_REPLAY_GROUP", "CN52").split(","):
            for case, question, days in GROUPS[group]():
                if os.getenv("AIKO_CASE") and case.name not in os.environ["AIKO_CASE"].split(","):
                    continue
                case = replace(case, name=group + "_" + case.name)
                collected = []
                sessions = [KEY]
                for i, line in enumerate(days):
                    stamp = now - timedelta(days=len(days) - i)
                    with timephrase.scoped_now(lambda stamp=stamp: stamp):
                        previous = (replace(line, name=case.name) if isinstance(line, Case)
                                    else Case(case.name, case.expected, line))
                        if os.getenv("AIKO_SEPARATE_CHATS") == "1":
                            sessions.append(f"fiction:earlier{i}")
                        collected.append(collect(root, client, args, embedder, previous,
                                                 sessions[-1]))
                final = case if group in {"CN72", "CN74"} else replace(case, history=())
                collected.append(collect(root, client, args, embedder, final))
                if case.name == "decisions_edited":
                    db = ChatDatabase(root / (case.name + ".db"))
                    with closing(db._get_conn()):
                        assert db.get_message_row(1).content == days[0]
                        assert db.update_message_content(1, case.message)
                answers = []
                for arm in ("notes", "full", "empty"):
                    branch = replace(case, name=case.name + "_" + arm)
                    if arm != "empty":
                        with (closing(sqlite3.connect(root / (case.name + ".db"))) as source,
                              closing(sqlite3.connect(root / (branch.name + ".db"))) as target):
                            source.backup(target)
                    prior = ("I'd love silence. " + question[question.index("Which"):]
                             if group == "revisit" else "")
                    result = later(root, client, args, embedder, branch, question,
                                   conversation=arm == "full", session_keys=sessions,
                                   previous_question=prior)
                    offered = [s for s in result["offered"] if s.startswith("- ")]
                    pages = [hit.get("text") for tool, page, ok in result["pages"]
                             if ok and tool == "recall" for hit in json.loads(page).get("hits", [])]
                    answers.append(dict(arm=arm, text=result["answer"], reader=result["reader"],
                                        calls=result["calls"], offered=offered, hits=pages))
                    if prior:
                        answers[-1]["prior"] = result["prior"]
                print(json.dumps(dict(case=case.name, expected=case.expected, seed=args.seed,
                                      sessions=len(sessions), collected=collected,
                                      answers=answers)), flush=True)


if __name__ == "__main__":
    run(trial, embedding=True)
