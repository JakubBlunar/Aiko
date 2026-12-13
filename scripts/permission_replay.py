"""Opt-in relationship prompts with generated follow-ups and reopened cooldowns."""
from contextlib import closing
import json
from types import SimpleNamespace as NS
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.relationship import candor_gate
from scripts.overnight_replay import run


def host_for(db):
    return NS(
        _settings=NS(agent=NS(candor_gate_enabled=True, decline_enabled=True)),
        _arc_store=NS(get_or_default=lambda uid: NS(arc="casual_check_in")),
        _relationship_axes_store=NS(get=lambda uid: NS(trust=.8)),
        _relationship_tenure_days=lambda: 90, _user_id="replay", session_key="replay:chat",
        _memory_settings=NS(), _chat_db=db,
    )


def dialogue(root, client, args, case, messages, prompt, cooldown, context=""):
    path = root / (case + ".db")
    history = []
    for index, text in enumerate(messages):
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            host = host_for(db)
            db.add_message(host.session_key, "user", text)
            guidance = prompt(host, index, text)
            history.append({"role": "user", "content": text})
            raw, usage = client.chat_json([
                {"role": "system", "content": "You are Aiko chatting with Robin. "
                 "Answer naturally in a short sentence or two.\n" + context + "\n" + guidance},
                *history,
            ], think=False, json_schema={"type": "object", "properties": {
                "reply": {"type": "string"}}, "required": ["reply"]},
                options={"temperature": .25, "num_predict": 180})
            reply = json.loads(raw)["reply"]
            history.append({"role": "assistant", "content": reply})
            db.add_message(host.session_key, "assistant", reply)
            print(json.dumps(dict(case=case, turn=index, seed=args.seed, model=args.model,
                                  calls=1, question=text, reply=reply, signals=[guidance[:55]],
                                  state=db.kv_get(cooldown), finish=usage.done_reason)), flush=True)


def taste(root, client, args, embeddings):
    for case, response in [("yes", "Yes, give me your honest take."),
                           ("decline", "No thanks."), ("move", "My seedlings sprouted!"),
                           ("fresh", "Sure, what do you think?")]:
        fresh = case == "fresh"
        label = "I dislike syrupy coffee." if fresh else "I dislike glossy photo prints."
        source = NS(kind="taste", subject="aiko", confidence=.9, concept_id=18, label=label)
        result = NS(stance_origin="concept", stance_memory_id=-18, stance_text=label,
                    trigger="contradiction_definite")
        view = NS(enabled=True, for_consumer=lambda name, s=source: [s])

        def prompt(host, index, text, result=result):
            if index == 0:
                return candor_gate.offer_for_stance(host, result)
            return candor_gate.follow_up(host, text)

        with patch("app.core.concepts.concept_view.concept_view_from", return_value=view):
            dialogue(root, client, args, case,
                     ["I love syrupy coffee!" if fresh else "Glossy photo prints are the best!",
                      response, "I'm going out for a walk."], prompt,
                     "aiko.candor.replay.last_offered")
        db = ChatDatabase(root / (case + ".db"))
        with closing(db._get_conn()), patch(
            "app.core.concepts.concept_view.concept_view_from", return_value=view
        ):
            assert db.kv_get("aiko.candor.replay.last_offered")
            assert not candor_gate.offer_for_stance(host_for(db), result)


def main():
    run(taste)


if __name__ == "__main__":
    main()
