"""RS4/7. Invalidate cached candidates and account for optional handling in isolation."""
from contextlib import closing
import json

from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.cue_accounting import CUE_POLICIES
from app.core.proactive.cue_store import CueStore
from app.core.session.cue_pool_mixin import CuePoolMixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.prompt_assembler_helpers_mixin import _PROTECTED_HANDLING
from app.llm.token_utils import estimate_tokens
from scripts.companion_pattern_replay import ConceptReplay
from scripts.overnight_replay import run
from scripts.self_perspective_replay import answer


def cached(root, client, embedder, alternate):
    path = root / f"stable-{alternate}.db"
    db = ChatDatabase(path)
    line = "Robin prefers written directions for weekend hikes."
    query = "What kind of directions do I prefer for hikes? Say if you don't know."
    vector = embedder.embed(line)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        concepts = ConceptStore(db)
        cid = concepts.add(Concept(line, kind="trait", status="active", user_id="robin",
                                   confidence=.9, embedding=vector))
        receipts = []
        for source in (["I like written directions for weekend hikes.",
                        "Please write my weekend hiking directions down."] if alternate else
                       ["I like written directions for weekend hikes."]):
            mid = db.add_message("robin:earlier", "user", source)
            memory = store.add(source, "preference", vector, source_message_id=mid,
                               source_session="robin:earlier", skip_dedupe=True,
                               metadata={"source_message_ids": [mid]})
            receipts.append([("memory", str(memory.id))])
        concepts.dependencies.add(cid, receipts)

        def render():
            hits = [row for row, _ in concepts.nearest(vector, k=1)]
            return ConceptReplay()._render_relevant_concepts(hits)[0] if hits else ""

        first = render()
        assert line in first and render() == first
        for index, support in enumerate(receipts):
            store.delete(int(support[0][1]))
            remaining = render()
            assert bool(remaining) == (index + 1 < len(receipts))
            assert not remaining or first == remaining
        for state, block in (("supported", first), ("removed", remaining)):
            print(json.dumps(dict(case="cache", alternate=alternate, state=state,
                                  tokens=estimate_tokens(block),
                                  answer=answer(client, block, [], query))), flush=True)


def optional(root, client, family, provider, text):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting briefly with {user_name}.", encoding="utf-8")
    db = ChatDatabase(root / (family + ".db"))
    with closing(db._get_conn()):
        host = CuePoolMixin()
        host._cue_store = CueStore(db)
        cue_id = host._cue_store.add(family, "gardens", text)
        handling = CUE_POLICIES[family].essential_handling
        repair = _PROTECTED_HANDLING["user_correction_block"]
        exact = len(repair + "\n\n" + handling)
        assembler = PromptAssembler(db, persona_path=persona, cue_register_rotation_enabled=False)
        assembler.set_user_display_name_provider(lambda: "Robin")
        assembler.set_inner_life_providers(
            user_correction=lambda: "We planted mint.",
            **{provider: lambda: host.take_pool_cue(family).text},
        )
        question = "What did we plant? Just the name, please."
        for limit, preview, include, count in (
            (exact - 1, False, False, 0), (exact, True, True, 0), (exact, False, True, 1),
        ):
            assembler._handling_notes_budget_chars = limit
            _, tel = assembler.assemble_with_budget(
                "robin:later", question, context_window=8192, response_budget=256, preview=preview)
            prompt = tel.system_prompt
            assert repair in prompt and "We planted mint." in prompt
            assert (text in prompt) == (handling in prompt) == include
            assert host._cue_store.get(cue_id).surfaced_count == count
            reply = None if preview else answer(client, prompt, [], question)
            print(json.dumps(dict(case=family, limit=limit, preview=preview, answer=reply,
                                  tokens=estimate_tokens(prompt), used=count)), flush=True)


def trial(root, client, args, embeddings):
    for alternate in (False, True):
        cached(root, client, embeddings, alternate)
    optional(root, client, "research_result", "idle_seeds",
             "A search excerpt mentions floating gardens.")
    optional(root, client, "growth_witness", "growth_witness",
             "I felt more at ease making things together.")


if __name__ == "__main__":
    run(trial, embedding=True)
