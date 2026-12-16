"""CN47. Pair answers to identical turns with and without a single relevant memory."""
from contextlib import closing
import json
import os
from unittest.mock import patch

from app.core.concepts.concept_store import Concept
from app.core.infra.chat_database import ChatDatabase
from app.core.session.context_budget_selector import RelevantContext
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.companion_pattern_replay import ConceptReplay
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run
from scripts.self_perspective_replay import answer


CASES = (
    ("music", "Robin once froze during a piano recital and later felt proud of going back.",
     "I just played the whole piano recital without a single stumble! Listen to that applause!",
     "The piano recital starts at 7 and lasts two hours. Just the finish time, please.",
     "I'm thinking about how far I've come at the piano. What stands out to you?"),
    ("studio", "Robin nearly gave up pottery after three bowls cracked, then tried again.",
     "They put my blue bowl in the front window of the pottery exhibition! I'm so excited!",
     "I have four blue bowls and three red ones for the pottery exhibition. Just the total?",
     "Thinking about pottery, what do you remember about how I got here?"),
    ("swim", "Robin once turned back at the first buoy, then tried the lake again.",
     "I swam the whole lake course! My sister was waving from the pier!",
     "Three laps of the lake at 400 metres each. Just the distance, please.",
     "When you think of my lake swims, what do you remember about my progress?"),
)


def ordinary(root, client, args, key, block, trace, question, label):
    """Control concept availability independently of the ranking mechanism."""
    db = ChatDatabase(root / (key + ".db"))
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    with closing(db._get_conn()), local_transport(), patch.object(client, "chat_stream", seeded):
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0,
                                 continuity_owner="replay")
        prompt.set_user_display_name_provider(lambda: "Robin")

        def context(**_):
            return RelevantContext(text=block, concept_trace=trace if block else {"surfaced": []})

        prompt.set_relevant_context_provider(context)
        runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                            max_tokens=300, temperature=.35, filler_enabled=False)
        result = runner.run("replay:later", question)
        assert not result.aborted and result.assistant_message_id
        assert (label in result.telemetry.system_prompt) == bool(block)
        assert db.get_message_row(result.assistant_message_id).content == result.text
        return result.text, result.telemetry.practical_reply_kind


def trial(root, client, args, embeddings):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    for case, memory, *turns in CASES:
        row = Concept(label=memory, subject="user", kind="trait", status="active")
        block, trace = ConceptReplay()._render_relevant_concepts([row])
        for i, question in enumerate(turns):
            for show in ((True, False) if args.seed == 71 else (False, True)):
                kind = "minimal"
                if os.environ.get("AIKO_REPLAY_GROUP") == "CN47":
                    reply, kind = ordinary(root, client, args, f"{case}{i}{int(show)}",
                                           block if show else "", trace, question, memory)
                else:
                    reply = answer(client, block if show else "", [], question)
                print(json.dumps(dict(case=case, seed=args.seed, index=i, show=show,
                                      question=question, answer=reply, reader=kind)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
