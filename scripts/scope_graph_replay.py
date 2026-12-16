"""CN45–46. Replay the same one-slot selection with and without the post-turn shadow."""
from contextlib import closing
from datetime import timedelta
import json
from time import perf_counter
from types import SimpleNamespace

from app.core.concepts.concept_applicability import (
    applicability_state, current_contexts, scope_hint,
)
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.concepts.selection_shadow import ShadowPool, compare
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.context_budget_selector import (
    ContextBudgetSelector, ContextCandidate, SourceBudget,
)
from app.llm.token_utils import estimate_tokens
from scripts.companion_pattern_replay import ConceptReplay
from scripts.overnight_replay import run
from scripts.self_perspective_replay import answer


SCOPE = (
    ("math", "learning", "Robin usually wants a complete worked example with the answer "
     "and all the steps when asking about a maths problem. Robin likes seeing the "
     "calculation first and then the working explained in plain language.",
     "When studying Robin wants a hint only, without the answer.",
     "I'm studying. Can you help with this maths problem, 15% of 60?",
     "Just chatting. What's 15% of 60?"),
    ("code", "troubleshooting", "Robin likes a brief explanation with a cause and a "
     "suggested fix when asking about Python programming errors. Robin usually "
     "likes knowing why an error occurs as well as how to fix it.",
     "While debugging Robin wants only the first thing to check.",
     "I'm debugging a Python error. My three-item list fails on index 3. Where do I start?",
     "I'm learning. What's the first index of a Python list?"),
)
GRAPH = (
    ("print", "Robin collects cyanotype printing techniques.",
     "Robin only rinses cyanotype prints after checking the exposure strip.",
     "What did I want to check before rinsing a cyanotype print?"),
    ("choir", "Robin runs recordings of the choir rehearsal.",
     "Robin checks everyone's consent before recording choir rehearsal.",
     "What do I check before recording the choir rehearsal?"),
)


def evaluate(db, client, args, embeddings, label, mode, general, detail, prompt, context=None,
             seed=None):
    store = ConceptStore(db)
    host = SimpleNamespace(_chat_db=db, _concept_store=store, _user_id="robin",
                           _suppress_generalized_children=lambda rows: rows)

    def candidate(line, score, cluster=False, source=0, style=None):
        kind = "communication_style" if style else "trait"
        row = Concept(label=line, kind=kind, status="active", user_id="robin",
                      embedding=embeddings.embed(line))
        cid = store.add(row)
        mid = source or db.add_message("robin:origin", "user", line)
        store.add_edge(ConceptEdge("message", str(mid), "concept", str(cid), "evidence"))
        if cluster:
            store.add_edge(ConceptEdge("cluster", "19", "concept", str(cid), "evidence"))
        extra = estimate_tokens(scope_hint(style)) + 8 if style else 0
        return ContextCandidate("concept", score, estimate_tokens(line) + 16 + extra, cid, row)

    pool, states, seeds, possible, contexts = [], {}, [], [], set()
    broad = candidate(general, .95)
    pool.append(broad)
    scopes = {}
    if context:
        scope = {"version": 1, "contexts": [{"name": context}],
                 "validity": {"until": "2026-11-23"}}
        exception = candidate(detail, .71, style=scope)
        scopes[exception.order] = scope
        contexts = current_contexts(prompt, scope=scope)
        state = applicability_state(scope, contexts)
        states[exception.order] = state
        if state == "matched":
            pool.append(exception)
    else:
        linked = candidate(seed, .75, True)
        candidate(detail, .68, True, 1 if mode == "echo" else 0)
        seeds = [broad.order]
        possible = [broad.payload, linked.payload]
    selector = ContextBudgetSelector({"concept": SourceBudget(cap=1)})
    live = selector.select({"concept": pool}, budget_tokens=96).by_source["concept"].chosen
    sample = ShadowPool("robin:later", "robin", pool, live, {r.order for r in live}, set(),
                        set(), states, contexts, seeds, possible, [], [], 4, .25,
                        embedding=embeddings.embed(prompt))
    start = perf_counter()
    report = compare(host, sample, prompt, None)
    elapsed = round((perf_counter() - start) * 1000, 3)
    assert report["estimated_tokens"] <= report["budget"]
    answers = {}
    roots = {}
    for arm in ("live", "combined"):
        rows = [store.get(i) for i in report[arm]]
        block, _ = ConceptReplay()._render_relevant_concepts(
            rows, style_states=states, style_scopes=scopes)
        answers[arm] = answer(client, block, [], prompt)
        roots[arm] = {str(e.src_id) for i in report[arm] for e in store.evidence_of(i)
                      if e.src_type == "message"}
    return dict(case=label + "_" + mode, seed=args.seed, states=states, ms=elapsed,
                cost=[report["budget"], report["estimated_tokens"]], walk=report["extra_walk"],
                reason=report["walk_reason"], added=len(roots["combined"] - roots["live"]),
                selected=[report["live"], report["combined"]], answers=answers)


def examples():
    for label, context, general, detail, question, other in SCOPE:
        for mode in ("active", "expired", "other"):
            yield label, mode, general, detail, other if mode == "other" else question, context
    for label, seed, detail, question in GRAPH:
        for mode in ("missing", "echo", "unrelated"):
            general = ("Robin has a long-running collection of postcards from different "
                       "places and likes to keep them in matching illustrated albums.")
            if mode == "echo":
                general = ("Before rinsing a cyanotype print Robin checks the exposure strip "
                           "as part of the printing process." if label == "print" else
                           "Before recording the choir rehearsal Robin checks that everyone "
                           "in the choir has consented.")
            if mode == "unrelated":
                question = "What did I ask about sorting the laundry?"
            yield label, mode, general, detail, question, None, seed


def trial(root, client, args, embeddings):
    for data in examples():
        db = ChatDatabase(root / f"{data[0]}-{data[1]}.db")
        moment = timephrase.now() + timedelta(days=2 if data[1] == "expired" else 0)
        with closing(db._get_conn()), timephrase.scoped_now(lambda m=moment: m):
            print(json.dumps(evaluate(db, client, args, embeddings, *data)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
