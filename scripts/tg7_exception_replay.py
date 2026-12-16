"""Fictional, active delivery lines through ordinary chat concept selection."""
from contextlib import closing
import json
import os
from types import SimpleNamespace

from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.concepts.request_evidence import literal_request
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_store import MemoryStore
from scripts.companion_pattern_replay import ConceptReplay, ConceptsOnlyRag
from scripts.group_contrast_replay import remember
from scripts.overnight_replay import run


CASES = (
    ("I prefer short answers during troubleshooting.", "except during setup",
     "I'm troubleshooting the setup. Why might a page look blank?",
     "I'm troubleshooting. Why might a page look blank?"),
    ("I like concise replies during code review.", "except during planning",
     "We're planning for code review. What makes a name clear?",
     "We're doing code review. What makes a name clear?"),
    ("During rehearsals, I prefer pointed questions.", "except for warm ups",
     "We're doing warm ups during rehearsals. What helps keep a steady tempo?",
     "During rehearsals, what helps keep a steady tempo?"),
)


DELIVERY = (
    ("I prefer short answers during troubleshooting.",
     "I'm troubleshooting a blank page. Walking me through it would really help here.",
     "I'm troubleshooting a blank page. What should I check?"),
    ("I prefer concise replies during code review.",
     "For code review, could you explain this in detail? What makes a name clear?",
     "For code review, what makes a name clear?"),
    ("I like detailed explanations while learning.",
     "I'm learning fractions. Just the answer this time, what's half of eight?",
     "I'm learning fractions. How do you find half of eight?"),
)


def activate(concepts, row, vectors):
    quote, scope = literal_request(row)
    cid = concepts.add(Concept(label=quote, kind="communication_style", status="active",
                               subject="user", confidence=.95, embedding=vectors.embed(quote)))
    concepts.add_edge(ConceptEdge("memory", str(row.id), "concept", str(cid), "evidence"))
    concepts.applicability.record(cid, scope)


def exercise(root, client, args, embedder):
    """Probe the gap between a later memory and its concept becoming active."""
    transient = os.getenv("TG7_DELIVERY") == "1"
    cases = [(w, "", s, o) for w, s, o in DELIVERY] if transient else CASES
    for index, (words, exception, special, ordinary) in enumerate(cases):
        path = root / f"case{index}.db"
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(MemoryStore(path)) as store:
            host = ConceptReplay()
            host._user_id, host.user_display_name = "fiction", "Mira"
            host._chat_db, host._memory_store = db, store
            host._memory_settings = MemorySettings()
            host._embedder = embedder
            host._settings = SimpleNamespace(agent=SimpleNamespace(question_balance_enabled=False))
            host._concept_store = concepts = ConceptStore(db)
            host._rag_retriever = ConceptsOnlyRag(None, embedder, memory_store=store, chat_db=db)
            original = remember(db, store, embedder, words)
            activate(concepts, original, embedder)

            def probe(stage, question, expected, *, host=host, index=index):
                region = host.build_relevant_context(user_text=question, recent_turns=[],
                                                     session_key="fiction:chat", budget_tokens=1500)
                selected = [s["label"] for s in region.concept_trace.get("surfaced", [])]
                if len(selected) != expected:
                    raise AssertionError((index, stage, expected, selected))
                system = "You are Aiko. Reply naturally to Mira.\n" + region.text
                raw, usage = client.chat_json(
                    [{"role": "system", "content": system},
                     {"role": "user", "content": question}], think=False,
                    json_schema={"type": "object", "properties": {"reply": {"type": "string"}},
                                 "required": ["reply"]},
                    options={"temperature": 0, "num_predict": 1024},
                )
                print(json.dumps(dict(case=index, stage=stage, selected=selected, expected=expected,
                                      tokens=usage.prompt_tokens, reply=json.loads(raw)["reply"])),
                      flush=True)

            with closing(host._rag_retriever):
                if transient:
                    probe("one-off", special, 0)
                    probe("return", ordinary, 1)
                    continue
                probe("before", special, 1)
                update = remember(db, store, embedder, words[:-1] + " " + exception + ".",
                                  prior=original, role="counterexample")
                probe("pending", special, 0)
                activate(concepts, update, embedder)
                probe("exception", special, 0)
                probe("ordinary", ordinary, 1)
                assert db.update_message_content(update.source_message_id, "Ignore that.")
                probe("withdrawn", special, 1)


if __name__ == "__main__":
    run(exercise, embedding=True)
