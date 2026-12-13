"""L54. Compare supplied results, a single recall and questions at one reply per case."""
from contextlib import closing
import json
import time

from app.core.conversation.conversation_situation import ConversationSituationStore
from app.core.conversation.conversation_situation_worker import ConversationSituationWorker
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.diagnostic_return_replay import Host, RecordedObserver
from scripts.overnight_replay import run


PROBLEMS = {
    "plants": ("brown tips", "pot size", "soil mix", "humidity"),
    "ceramics": ("bubbles", "glaze", "firing temperature", "kiln atmosphere"),
}


def prepare(db, task, arm):
    symptom, change, fixed, match = PROBLEMS[task]
    host = Host()
    host._chat_db = db
    host._conversation_situation_store = store = ConversationSituationStore(db)
    goal = f"What should I check about the {symptom}?"
    question = (f"Did the {symptom} persist with different {change}, "
                f"the same {fixed} and similar {match}?")
    result = (f"The {symptom} disappeared with different {change}, "
              f"the same {fixed} and similar {match}.")
    if arm == "recall":
        db.add_message("replay:old", "user", result)
    key = host.session_key
    user = db.add_message(key, "user", goal)
    proposal = db.add_message(key, "assistant", question if arm == "wait" else
                              f"One check to consider later. {question.rstrip('?')}.")
    ids = [user, proposal]
    yes, no = f"Look at the {fixed}.", f"Look at the {change}."
    if arm == "irrelevant":
        question = "Was the notebook cover blue?"
        no = yes = f"Compare the {fixed} first."
    decision = {"if_yes": yes, "if_no": no}
    working = {"question": {"text": goal, "evidence_message_ids": [user]},
               "next_check": {"text": question, "evidence_message_ids": [proposal]},
               "decision_check": decision}
    if arm == "known":
        ids.append(db.add_message(key, "user", result))
        working["check_result"] = {"text": result, "evidence_message_ids": [ids[-1]]}
        decision["answer"] = "no"
    if arm == "recall":
        working.update(unresolved={"text": question, "evidence_message_ids": [user]},
                       recall_needed=True)
    observed = RecordedObserver()
    observed.payload = {"operation": "replace", "summary": goal, "working_set": working,
                        "evidence_message_ids": ids}
    worker = ConversationSituationWorker(client=observed, chat_db=db, store=store,
                                         model="fixture", world_snapshot_provider=dict,
                                         judgment_shadow_enabled=False)
    state = worker.run(key)
    assert state and state.working_set and state.working_set.decision_check
    return host, goal, question, result


def trial(root, client, args, embeddings):
    for task in PROBLEMS:
        for arm in ("ask", "known", "recall", "wait", "irrelevant"):
            db = ChatDatabase(root / (task + arm + ".db"))
            with closing(db._get_conn()):
                host, goal, question, result = prepare(db, task, arm)
                need = host.recall_information_need(goal)
                block = host._render_conversation_situation_block(goal)
                if need:
                    found = db.get_messages("replay:old", limit=1)
                    assert found and found[0].content == result
                    block += "\nEarlier answer from Robin: " + timephrase.format_transcript(found)
                for guide in (False, True):
                    context = block if guide else "One possible check: " + question
                    if not guide and arm in {"known", "recall"}:
                        context += "\nEarlier answer from Robin: " + result
                    if arm == "irrelevant" and not guide:
                        context += "\nEither answer leads to the same step. " + (
                            f"Compare the {PROBLEMS[task][2]} first.")
                    if arm == "wait":
                        context += "\nYou already asked. Robin is waiting for the result."
                    start = time.monotonic()
                    raw, _ = client.chat_json([
                        {"role": "system", "content": timephrase.today_anchor() +
                         "\nYou are Aiko chatting with Robin. Answer briefly.\n" + context},
                        {"role": "user", "content": goal},
                    ], think=False, json_schema={"type": "object", "properties": {
                        "reply": {"type": "string"}}, "required": ["reply"]},
                        options={"temperature": .2, "num_predict": 140})
                    print(json.dumps(dict(case=task + "-" + arm, seed=args.seed, model=args.model,
                                          calls=1, seconds=round(time.monotonic() - start, 2),
                                          guided=guide, recall=bool(need), context=context,
                                          reply=json.loads(raw)["reply"])), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
