"""CN74. Shift one meaningful report across a full fictional extraction window."""
import json
import os
from unittest.mock import patch

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.overnight_replay import run

ROUTINE = (
    ("I pulled out a chair.", "Make yourself comfortable."),
    ("I pushed the mug over a little.", "That clears a bit of space."),
    ("I picked up a pencil.", "Ready."),
    ("I folded the napkin.", "Neat."),
    ("I took a sip of water.", "Mm."),
    ("I stretched my arms.", "That looks relaxing."),
    ("I opened the window.", "A little air."),
    ("I set down the pencil.", "Okay."),
    ("I adjusted the lamp.", "Better?"),
    ("I put my glasses on.", "There you go."),
    ("I turned the page.", "Go ahead."),
    ("I straightened a cushion.", "Nice."),
    ("I checked the clock.", "Mm."),
    ("I moved the music stand a little to the left.", "Plenty of room."),
)
CHANGES = (
    ("project", "My community garden project has secured a permanent location at Oak Park."),
    ("first", "I moved the music stand all by myself for the first time since my wrist healed."
              " That's a big step for me."),
    ("venue", "My choir's weekly practice has moved from Elm Hall to Brook Hall."),
    ("plan", "I'm planning to take the evening train to the coast on November 24, 2026."),
)


def successive(root, client, args, embedder):
    """Reopen the same fictional chat and check what the second collector actually saw."""
    for label, earlier, later, expected in (
        ("repeat", "I prefer paper maps for hiking.", "I prefer paper maps for hiking.",
         "one preference"),
        ("different", "I prefer paper maps for hiking.", "I prefer digital maps for driving.",
         "both scopes"),
        ("move", "My workshop is at Elm Hall.",
         "Correction. My workshop moved from Elm Hall to Pine Hall.", "replace Elm with Pine"),
        ("switch", "My class has switched from mornings to evenings.",
         "My class has switched from evenings to mornings.", "two changes in order"),
    ):
        prompts = []
        original = client.chat_json

        def capture(messages, *, send=original, seen=prompts, **kwargs):
            if kwargs.get("surface") == "memory_extractor":
                seen.append(messages[-1]["content"].partition("New turns since")[0])
            return send(messages, **kwargs)

        with patch.object(client, "chat_json", capture):
            before, after = [exercise(root, client, args, embedder, Case(label, expected, line),
                                      mode="collector") for line in (earlier, later)]
        print(json.dumps(dict(case=label, expected=expected, seed=args.seed,
                              earlier=before["stored"], first_batch=before["batch"],
                              first_proposals=before["proposals"], seen=prompts[-1],
                              proposals=after["proposals"], stored=after["stored"],
                              finish=[before["finish"], after["finish"]])), flush=True)


def cases(changes=CHANGES):
    for name, fact in changes:
        for index in (0, len(ROUTINE)):
            turns = list(ROUTINE)
            turns.insert(index, (fact, "That's quite a change."))
            history = tuple(item for u, a in turns[:-1] for item in (("user", u), ("assistant", a)))
            yield Case(f"{name}_{index}", fact, turns[-1][0], history=history)


def trial(root, client, args, embedder):
    """Check proposed order and final admissions at both ends of a full batch."""
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        if os.getenv("AIKO_REPLAY_GROUP") == "successive":
            return successive(root, client, args, embedder)
        for case in cases():
            print(json.dumps(exercise(root, client, args, embedder, case)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
