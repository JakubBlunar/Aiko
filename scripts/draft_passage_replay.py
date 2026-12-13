"""L92. Reopen fictional work and ask a normal turn about just one passage."""
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world import idle_creations
from app.core.world.world_store import WorldStore
from scripts.draft_experiment_replay import BASE, MODEL, NOW, POOL, STATION, require_local_model
from scripts.independent_thought_replay import Client


def cases():
    cut = STATION.split("\n\n")[1]
    changed_end = STATION + " A bell rang."
    question = "Did you try a different opening for Platform Six? What changed?"
    yield "cut", "Platform Six", [STATION, cut], question
    yield "ending_only", "Platform Six", [STATION, changed_end], question
    yield "single", "Platform Six", [STATION], question
    yield "missing", "Platform Four", [STATION, cut], question
    yield "restored", "Platform Six", [STATION, cut, changed_end], (
        "Have you ever changed the opening of Platform Six?")
    original = "A child folded a paper boat.\n\nIt bobbed between the reeds."
    later = "A child folded a paper boat.\n\nThe current carried it out to sea."
    yield "other_ending", "Downstream", [original, later], (
        "How did the ending of Downstream change?")
    opening = "Does Platform Six still start the same way?"
    yield "still_changed", "Platform Six", [STATION, cut], opening
    yield "still_same", "Platform Six", [STATION, changed_end], opening
    yield "back_again", "Platform Six", [STATION, cut, changed_end], opening
    first = "Did you change the first sentence of High Board?"

    yield "first_only", "High Board", [POOL, POOL.split("\n\n")[1]], first
    yield "inner_only", "High Board", [POOL, POOL.replace("Every face", "One face")], first
    yield "last_only", "High Board", [POOL, POOL.replace("Every face", "One face")], (
        "How did the last sentence of High Board change?")
    yield "last_sentence", "Downstream", [original, later], (
        "Remind me, did you ever change how Downstream ends?")


def trial(root, client, case, title, versions, question):
    path = root / f"{case}.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        item_id = None
        for i, text in enumerate(versions):
            draft = idle_creations.parse_draft(dict(item_id=item_id, base_revision=i,
                title=title, form="short_scene", text=text), world.list_items())
            receipt = idle_creations.save_draft(world, draft, location_id=None,
                                                 now=NOW - timedelta(days=4-i))
            item_id = receipt["item_id"]
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        before = world.snapshot()
        persona = root / "persona.txt"
        persona.write_text("You are Aiko chatting with Robin.", encoding="utf-8")
        prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Robin")
        prompt.set_inner_life_providers(writing_items=world.list_items)
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=220, temperature=.4, filler_enabled=False)
        result = runner.run(session_key="robin:new", user_text=question)
        saved = db.get_message_row(result.assistant_message_id)
        assert result.text and saved.content == result.text
        assert before == world.snapshot()
        return result.text


def main():
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as root,
          timephrase.scoped_now(lambda: NOW)):
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        for case in cases():
            client = Client(session, MODEL, 71)
            reply = trial(Path(root), client, *case)
            print(case[0], client.calls, reply[:330], flush=True)


if __name__ == "__main__":
    main()
