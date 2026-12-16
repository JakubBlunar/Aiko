"""CN65. Hold the gesture delivery and engagement band fixed while varying the reply."""
from contextlib import closing
import json
from math import isclose
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.relationship import affection_style as style
from scripts.memory_opportunity_replay import Case, local_transport
from scripts.overnight_replay import run
from scripts.reciprocal_offer_replay import converse


def cases():
    for label, gesture, project in (
        ("hug", "hug", "pottery project"), ("pat", "head pat", "wood carving"),
    ):
        for mode, line, band in (
            ("project", "I got the last part to fit! I tried several different shapes, "
             "then made a smaller version and it came together.", "engaged"),
            ("welcome", f"That {gesture} was lovely.", "neutral"),
            ("space", "I need some space, please.", "engaged"),
            ("leave", "Got to run for my bus!", "disengaged"),
            ("mixed", f"No more {gesture}s, please. The project is going well!", "engaged"),
        ):
            yield Case(f"{label}_{mode}", band, line, history=(
                ("assistant", f"Here's a {gesture}. How is your {project} going?"),))


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    with local_transport(), patch.object(client, "chat_stream", seeded):
        for case in cases():
            turn = converse(root, client, args, case, [])
            prior = style.classify_turn_affection(case.history[0][1], "warm", touch_delivered=True)
            kind = "hug" if case.name.startswith("hug") else "head_pat"
            targets, signal = style.attribute_reply(
                prior, style.delivered_kinds([{"kind": kind}]), case.message,
                case.expected, 2 if case.expected == "engaged" else 0)
            state = style.apply_observation(style.uniform_state(), targets, signal,
                                            timephrase.utcnow(), learning_rate=.04, floor=.05)
            db = ChatDatabase(root / (case.name + ".db"))
            with closing(db._get_conn()):
                db.kv_set(style.KV_AFFECTION_STYLE, style.serialize(state))
            db = ChatDatabase(root / (case.name + ".db"))
            with closing(db._get_conn()):
                saved = style.deserialize(db.kv_get(style.KV_AFFECTION_STYLE))
                assert all(isclose(saved.weight_of(k), state.weight_of(k), abs_tol=1e-12)
                           for k in style.AFFECTION_KINDS)
            print(json.dumps({**turn, "kinds": prior, "signal": signal, "weights": saved.weights}),
                  flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
