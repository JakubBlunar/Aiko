"""Two candidate observations in fictional troubleshooting exchanges."""
from contextlib import closing
import json

from app.core.conversation.conversation_situation import (
    ConversationSituationStore, _extract_json_object,
)
from app.core.conversation.conversation_situation_worker import ConversationSituationWorker
from app.core.infra.chat_database import ChatDatabase
from scripts.diagnostic_return_replay import Host
from scripts.overnight_replay import run
from scripts.self_perspective_replay import answer

PROBLEMS = {
    "press": ("Why do my prints have streaks?", "Does a fresh plate also leave streaks?",
              "Inspect the roller.", "Inspect the original plate.",
              "The fresh plate also leaves streaks."),
    "light": ("Why does my reading lamp flicker?", "Does it flicker on another socket?",
              "Inspect the lamp.", "Inspect the original socket.",
              "It stopped flickering on another socket."),
}


def exchange(problem, arm):
    goal, check, yes, no, result = PROBLEMS[problem]
    if arm == "irrelevant":
        no = yes
    plan = (f"Possible test: {check[:-1]}. If yes, {yes} If no, {no} "
            "Another possible check is whether the notebook is blue. "
            "That makes no difference to either step.")
    if arm == "competing":
        other = "Check: Is the notebook blue. If no, Keep it. If yes, Keep it. "
        plan = other + plan if problem == "press" else plan + " " + other
    history = [("user", goal), ("assistant", plan)]
    if arm == "known":
        history.append(("user", result))
    if arm == "pending":
        history.extend([("assistant", check), ("user", "I'm still waiting for that result.")])
    if arm == "recall":
        history.append(("user", "I already told you the result in our earlier chat."))
    return history


def trial(root, client, args, embeddings):
    for problem, (goal, _, _, _, result) in PROBLEMS.items():
        for arm in ("ask", "known", "pending", "irrelevant", "recall", "competing"):
            db = ChatDatabase(root / (problem + arm + ".db"))
            with closing(db._get_conn()):
                host = Host()
                host._chat_db = db
                host._conversation_situation_store = store = ConversationSituationStore(db)
                if arm == "recall":
                    db.add_message("replay:old", "user", result)
                history = exchange(problem, arm)
                for role, line in history:
                    db.add_message(host.session_key, role, line)
                worker = ConversationSituationWorker(
                    client=client, chat_db=db, store=store, model=args.model,
                    world_snapshot_provider=dict, judgment_shadow_enabled=False)
                before = len(client.responses)
                state = worker.run(host.session_key)
                observed = _extract_json_object(client.responses[before][0]) or {}
                notes = state.working_set if state else None
                context = host._render_conversation_situation_block(goal)
                need = bool(host.recall_information_need(goal))
                if need and arm == "recall":
                    saved = db.get_messages("replay:old", limit=1)
                    assert saved[0].content == result
                    context += "\nEarlier answer from Robin: " + saved[0].content
                reply = answer(client, context, [dict(role=r, content=t) for r, t in history], goal)
                print(json.dumps(dict(case=problem + "-" + arm, seed=args.seed, need=need,
                                      calls=len(client.responses) - before,
                                      observed=observed.get("check_status"),
                                      ended=observed.get("explicit_end"),
                                      decision=str(notes.decision_check if notes else None),
                                      context=context, reply=reply)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
