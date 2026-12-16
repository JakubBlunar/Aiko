"""CN05. Compare target reuse with a second first-hop credit entirely offline."""
from contextlib import closing, ExitStack
from datetime import timedelta
import json
import re
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory import relation_curiosity as links
from app.core.memory.memory_store import MemoryStore
from app.core.proactive import curiosity_worker
from app.core.proactive.curiosity_worker import CuriosityWorker
from app.llm.search.wikidata import intent
from scripts.overnight_replay import run
from scripts.public_relation_replay import record


CASES = (
    ("credit", "I wonder who composed it."),
    ("confirm", "Was she really the one who wrote the music for it?"),
    ("technique", "I'd like to know how she layered the voices in it."),
    ("settled", "That was the credit I was looking for."),
    ("instrument", "I wonder whether she used any brass instruments in it."),
    ("repeat", "I'm curious who taught her composition."),
    ("length", "I'm wondering how long she spent on this piece."),
    ("lesson", "I'd like to find out who her composition teacher was."),
)


def example(store, title):
    for mid, name in [(101, "Late Cinder"), (102, title)]:
        row = record(mid, name)
        parent = store.add(row.content, row.kind, row.embedding, metadata=row.metadata,
                           source_session="fiction", source_message_id=None)
        if mid == 101:
            question = "Who taught Ida Lark composition?"
            meta = links.follow_up(store, links.opportunity(store, name, ""), question)
            assert meta
            store.add(question, "open_question", row.embedding, source_session="fiction",
                      source_message_id=None, tier="scratchpad", metadata={
                          **meta, "curiosity_purpose": "research",
                          "curiosity_resolved_at": timephrase.utcnow().isoformat(),
                      })
    assert links.opportunity(store, title, "") is None
    return parent


def alternative(store, fact):
    # Compare independently encountered works. This deliberately does not
    # change authorization in the running worker.
    return any((r.metadata.get("relation_parent") or {}).get("statement") == fact.statement_id
               for k in ("open_question", "curiosity_finding") for r in store.iter_by_kind(k))


def distinct(fact, question):
    """Offline only. Require a second work and check confirmations as credits too."""
    if not links.mentions(question, fact.subject):
        return False
    form = re.fullmatch(r"(?:did|does|do)\s+" + re.escape(fact.target) + r"\s+(.+)\?",
                        question, re.I)
    if form:
        action, _, rest = form[1].partition(" ")
        verb = {"write": "wrote", "compose": "composed", "direct": "directed",
                "perform": "performed", "create": "created"}.get(action.lower(), action)
        if intent(f"Who {verb} {rest}?") == (fact.property_id, fact.subject):
            return False
    return not links._repeats_credit(fact, question)


def trial(root, client, args, embeddings):
    title = "River Glass" if args.seed == 71 else "Paper Lantern"
    for label, thought in CASES:
        for arm in ("target", "statement", "specific"):
            path = root / (label + arm + ".db")
            drafts = []

            def chat(messages, *, options, drafts=drafts, **kwargs):
                raw, usage = client.chat_json(messages, options=options, format_json=False,
                                              surface="curiosity_worker")
                drafts.append((raw, usage.done_reason))
                return raw

            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                parent = example(store, title)
                worker = CuriosityWorker(
                    ollama=SimpleNamespace(chat=chat), memory_store=store,
                    embedder=SimpleNamespace(embed=lambda _, p=parent: p.embedding),
                    model=args.model,
                    min_turns_between=1, min_seconds_between=0, subject_quota=1.,
                    user_display_name_provider=lambda: "Mira",
                )
                with ExitStack() as stack:
                    if arm != "target":
                        stack.enter_context(patch.object(links, "_used", alternative))
                    if arm == "specific":
                        asked = timephrase.format_memory_block(
                            list(store.iter_by_kind("open_question")), header="Already pursued")
                        system = curiosity_worker._RELATION_PROMPT + (
                            "\nThis person came up before. PASS if you already have the credit, "
                            "are wondering about that same credit another way, or have pursued "
                            "this same question. Only a genuinely new detail specific to this "
                            "second work matters. Name both the person and this work.\n" + asked)
                        stack.enter_context(patch.object(curiosity_worker, "_RELATION_PROMPT",
                                                         system))
                    worker.maybe_run(session_key="fiction", user_text=title + ", yeah.",
                                     assistant_text=parent.content + " " + thought,
                                     arc_label="casual_check_in")
                if arm == "target":
                    assert not drafts and worker.stats()["skipped_no_topic"], drafts
                else:
                    assert len(drafts) == 1 and drafts[0][1] == "stop", drafts
            with closing(MemoryStore(path)) as store:
                rows = [r for r in store.iter_by_kind("open_question") if r.id > parent.id]
                assert len(rows) <= 1
                saved = rows[0] if rows else None
                eligible = False
                if saved and saved.metadata.get("relation_parent"):
                    assert links.parent_current(store, saved)
                    fact = links.Statement(**parent.metadata["public_relation"])
                    eligible = distinct(fact, saved.content)
                    assert not links.parent_current(
                        store, saved, now=timephrase.utcnow() + timedelta(days=4))
                    store.delete(parent.id)
                    assert not links.parent_current(store, saved)
                print(json.dumps(dict(case=label, arm=arm, seed=args.seed,
                                      draft=drafts[0][0] if drafts else None,
                                      saved=saved.content if saved else "",
                                      eligible=eligible,
                                      purpose=saved.metadata["curiosity_purpose"] if saved else "",
                                      linked=bool(saved and saved.metadata.get(
                                          "relation_parent")))),
                      flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
