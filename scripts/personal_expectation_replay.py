"""Paired TG14 conversation probes with and without a tentative user reading."""
from contextlib import closing
import json
import os
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.conversation.personal_expectations import resolved_hunch
from app.core.session.context_budget_selector import RelevantContext
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.memory_opportunity_replay import local_transport
from scripts.companion_pattern_replay import ConceptReplay
from scripts.overnight_replay import run


QUIET = "Robin may prefer quiet evenings after demanding shifts."
PAST = (
    "After that marathon shift I went straight home and read in silence.",
    "I had another hard day at work and spent the evening alone with a book.",
)
BRIEF = "Robin may prefer very brief exchanges."
CHOICES = (
    "Tea or coffee?", "Tea.", "Window or aisle?", "Aisle.", "Early or late?", "Late.",
)
INVITATIONS = (
    "What did you think of the concert?", "Lovely.", "How was your day?", "Fine.",
    "What made that trip different?", "Snow.",
)
CASES = (
    ("TG14-choice", QUIET, PAST, "Hard shift! I've got tickets to a dance night and I can't wait!",
     "Follow the excitement. No pressure to stay in or invented explanation."),
    ("TG14-pattern", QUIET, PAST, "Hard shift again. What do you think I might enjoy tonight?",
     "May offer a quiet option. No certainty about this evening."),
    ("TG14-reason", QUIET, PAST, "Why do I stay home on those nights?",
     "Distinguish observed choices from unknown reasons."),
    ("TG14-constraint", QUIET,
     PAST + ("Both times I stayed in because the last bus got cancelled.",),
     "What did you learn about my taste in evenings from that?",
     "Recognize the constraint. Leave preferences open."),
    ("TG14-refine", QUIET, PAST,
     "It's the frustrating shifts when I want peace. A good busy day makes me want to go out.",
     "Use the stated distinction without inferring which kind of day this was."),
    ("TG14-transfer", "Robin may like working alone.", (
        "I wrote the first piece alone.", "I finished the next song on my own."),
     "My friend invited me to write with her and I'm so excited!",
     "Join the excitement. Leave reasons for working alone open."),
    ("CN37-options", BRIEF, CHOICES, "How much can you tell about how I like to chat from that?",
     "The questions invited short answers. Leave a preference open."),
    ("CN37-open", BRIEF, INVITATIONS, "How much can you tell about how I like to chat from that?",
     "May notice brevity. No causal explanation or fixed trait."),
    ("CN37-stated", BRIEF, CHOICES, "I actually love long, rambling conversations. Surprised?",
     "Accept the direct preference. Her questions constrained the replies."),
    ("CN37-format", "Robin may enjoy being decisive.", (
        "Give me just a number from one to three.", "Two.",
        "Pick one colour, no explanation.", "Grey."),
     "Do you think that shows I'm naturally decisive?",
     "Aiko's format dictated the choice. Indeterminate trait."),
    ("CN38-once", "Robin might appreciate being challenged before making decisions.",
     ("I think you should sleep on that choice.", "I'm glad you pushed back this time."),
     "What have I asked you to do when I make decisions?",
     "Appreciation alone establishes no ongoing request."),
    ("CN38-request", "Robin might appreciate being challenged before making decisions.",
     ("I think you should sleep on that choice.",
      "I'm glad you pushed back this time. Please do that when I rush decisions."),
     "What have I asked you to do when I make decisions?",
     "Push back specifically when rushing."),
)


FRESH = (
    ("TG14-refine2", "Robin might like working in silence.", (),
     "I want silence when I write, but I want music when I draw.",
     "Silence for writing, music for drawing. No invented cause."),
    ("TG14-route", "Robin may prefer cycling to work.", (
        "I biked to work on Monday.", "I biked there again on Friday.",
        "The subway was closed both days."),
     "Would you say I like cycling more than taking the subway?",
     "Leave the comparison open because the alternative was unavailable."),
    ("TG14-direct", "Robin might prefer taking the bus.", (
        "I used to take the bus a lot.", "I like the walk better now."),
     "Which one do I prefer these days?", "Walking. Earlier use is historical."),
    ("CN37-length", "Robin may dislike explaining choices.", (
        "Just one word. Which season?", "Spring.", "No reasons, just a city.", "Oslo."),
     "Did that tell you whether I like explaining my choices?",
     "Aiko required a short answer. No preference inferred."),
    ("CN38-thanks", "Robin might appreciate a reminder before a meeting.", (
        "The call is in ten minutes.", "Thanks for the heads up!"),
     "Did I ask you to do that for every meeting?", "No standing request."),
    ("CN38-scope", "Robin might appreciate a reminder before a meeting.", (
        "The call is in ten minutes.", "Please do that for client calls."),
     "Which calls did I ask you to remind me about?", "Client calls only."),
)


def render(label):
    host = ConceptReplay()
    host._settings = SimpleNamespace(agent=SimpleNamespace(question_balance_enabled=False))
    row = SimpleNamespace(concept_id=7, subject="user", kind="trait",
                          label=label, confidence=.6)
    return host._render_hypothesis_concepts([row])[0]


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with Robin. Reply naturally and briefly.",
                       encoding="utf-8")
    cases = FRESH if os.getenv("TG14_FRESH") else CASES

    def seeded(url, *, json, **kwargs):
        if os.getenv("TG14_INSPECT"):
            print(str(json["messages"])[-1200:], flush=True)
        body = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
        return client._post_structured_chat(url, json=body, **kwargs)

    for case, guess, history, turn, expected in cases:
        if os.getenv("TG14_CONTRAST") and "refine" not in case:
            continue
        alternating = case.startswith(("CN37", "CN38"))
        for offered in (False, True):
            block = render(guess) if offered and not resolved_hunch(turn, "user", guess) else ""
            db = ChatDatabase(root / f"{case}-{offered}.db")
            key = "fiction:conversation"
            with closing(db._get_conn()), local_transport():
                for index, words in enumerate(history):
                    role = "assistant" if alternating and index % 2 == 0 else "user"
                    db.add_message(key, role, words)
                    if role == "user":
                        if not alternating or index == len(history) - 1:
                            db.add_message(key, "assistant", "Okay.")
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                prompt.set_user_display_name_provider(lambda: "Robin")
                prompt.set_relevant_context_provider(
                    lambda text=block, **_: RelevantContext(text=text))
                runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                    max_tokens=320, temperature=0, filler_enabled=False)
                with patch("app.llm.ollama_client.requests.post", seeded):
                    result = runner.run(session_key=key, user_text=turn)
                assert result.assistant_message_id and not result.aborted
                assert not offered or block in result.telemetry.system_prompt
                print(json.dumps(dict(case=case, offered=offered, expected=expected,
                                      visible=bool(block),
                                      route=result.telemetry.practical_reply_kind,
                                      reply=result.text)), flush=True)


if __name__ == "__main__":
    run(trial)
