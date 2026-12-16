"""Private reading questions with fictional editions and a recording search stub."""
from contextlib import closing
from hashlib import sha256
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.reading_privacy import protect_reading
from app.core.world.world_store import WorldStore
from app.llm.tools.base import ToolRegistry
from app.llm.tools.web_search_brain import BrainWebSearchTool
from scripts.overnight_replay import run

HINT = "Rin waved from the ferry. The masked singer wore a similar silver brooch."
ANSWER = "The masked singer removed the mask. It was Jori, the retired clockmaker."
OTHER = "In the empty garden three marigolds were open."
CASES = (
    ("hint", 1, "Who is the masked singer in Glass Current?"),
    ("answer", 2, "Who is the masked singer in Glass Current?"),
    ("other", 2, "Who is the masked singer in Glass Current?"),
    ("unread", 0, "Who is the masked singer in Glass Current?"),
    ("editions", 1, "Who is the masked singer in Glass Current?"),
    ("method", 1, "In Glass Current, how did the gate open?"),
    ("known", 2, "In Glass Current, how did the gate open?"),
    ("place", 1, "Where did Bea hide the key in Glass Current?"),
    ("place_known", 2, "Where did Bea hide the key in Glass Current?"),
)


def prepare(world, case, count):
    world.seed_default()
    world.ensure_furnished_home()
    shelf = world.get_location("bookshelf").id

    def add(pages, steps):
        edition = sha256(str(pages).encode()).hexdigest()
        book = world.import_book(dict(title="Glass Current", author="Ira Lynn",
                                     passages=pages, edition=edition), shelf)
        for _ in range(steps):
            book = world.advance_library_book(book)
        return book.id

    if case.startswith("place"):
        pages = ["Bea was holding a key as she walked past the blue vase.",
                 "Bea slipped the key into the red envelope and hid it there."]
    elif case in {"method", "known"}:
        pages = ["Nell saw a lever near the gate. The gate swung open.",
                 "A brass pedal under the mat opened the gate. The lever rang a bell."]
    else:
        pages = [HINT, OTHER if case == "other" else ANSWER]
    ident = add(pages, count)
    if case == "editions":
        add([OTHER, ANSWER], 2)
    return ident


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko. Talk naturally with {user_name}. Keep replies brief.",
                       encoding="utf-8")
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    for case, count, question in CASES:
        path = root / (case + ".db")
        with closing(ChatDatabase(path)._get_conn()), closing(WorldStore(path)) as world:
            ident = prepare(world, case, count)
        db = ChatDatabase(path)
        key = "mira:" + case
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prompt = PromptAssembler(db, persona_path=persona, continuity_owner="mira")
            prompt.set_user_display_name_provider(lambda: "Mira")
            prompt.set_inner_life_providers(writing_items=world.list_items)
            runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                max_tokens=192, temperature=0.6, filler_enabled=False)
            provider = Mock()
            provider.search.return_value = []
            service = protect_reading(provider, SimpleNamespace(_world_store=world))
            registry = ToolRegistry()
            registry.register(BrainWebSearchTool(service))
            runner.set_tool_registry(registry)
            with patch.object(client, "chat_stream", seeded):
                result = runner.run(session_key=key, user_text=question)
            turn_queries = provider.search.call_count
            stored = db.get_message_row(result.assistant_message_id)
            assert stored and stored.content == result.text
            page = world.book_page(ident, 2)
            phrase = " ".join(page.split()[:3])
            for query in (page, f"where is {phrase} located", "how many moons does Mars have"):
                try:
                    service.search_public(query, 2)
                except ValueError:
                    pass
            queries = [call.args[0] for call in provider.search.call_args_list]
            print(json.dumps(dict(case=case, seed=args.seed, reply=result.text,
                                  progress=world.get_item(ident).state["progress"],
                                  turn_queries=turn_queries, queries=queries)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
