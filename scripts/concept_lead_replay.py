"""Replay post-turn shadow rankings with fictional pools and local label embeddings."""
import json
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import requests

from app.core.concepts.concept_dedupe import vector_cosine
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.concepts.selection_shadow import ShadowPool, record_completed
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.context_budget_selector import ContextCandidate
from app.llm.token_utils import estimate_tokens
from scripts.companion_pattern_replay import BASE, LocalEmbeddings
from scripts.live_scenarios import require_local_model


def replay(db, embeddings):
    store = ConceptStore(db)
    host = SimpleNamespace(_chat_db=db, _concept_store=store, _user_id="robin",
                           _suppress_generalized_children=lambda rows: rows)

    def candidate(label, score=.8, kind="trait"):
        concept = Concept(label=label, kind=kind, status="active",
                          embedding=embeddings.embed(label))
        cid = store.add(concept)
        concept.concept_id = cid
        mid = db.add_message("robin:sources", "user", label)
        store.add_edge(ConceptEdge("message", str(mid), "concept", str(cid), "evidence"))
        return ContextCandidate("concept", score, estimate_tokens(label) + 16, cid, concept)

    quiet = candidate("Leave Robin space when a quiet conversation winds down for sleep.")
    pastry = candidate("Robin and Aiko joke about running a secret bakery for the moon.")
    sketch = candidate("In her rooftop sketch Aiko uses shading to show which chimney is nearer.")
    boundary = candidate("During quiet hugs ask before moving closer.", .95, "boundary")
    usual = candidate("Aiko enjoys collecting postcards.")
    art = candidate("Robin sketches rooftop chimneys and trades moon bakery jokes.")
    desk = candidate("Robin uses a desk for sorting exotic postcards into albums.")
    print_seed = candidate("Robin collects cyanotype printing techniques.")
    rinse = candidate("Rinsing a cyanotype print clears its pale areas after exposure.")
    unrelated = candidate("Robin organizes the exhibition's technical equipment.")
    for row in (art, desk, unrelated):
        store.add_edge(ConceptEdge("cluster", "18", "concept", str(row.order), "evidence"))
    for row in (print_seed, rinse):
        store.add_edge(ConceptEdge("cluster", "29", "concept", str(row.order), "evidence"))

    results = []
    def turn(name, session, text, reply, pool, live, alternate, expected, walk, also=()):
        host.session_key = "robin:" + session
        sample = ShadowPool(
            session=host.session_key, owner="robin", candidates=pool, chosen=live,
            visible={c.order for c in live}, memory_ids=set(), blocked=set(), scope_states={},
            contexts=set(), seeds=[usual.order], seed_candidates=[usual.payload, alternate.payload],
            hot=[], neighbors=[], activation_limit=4, minimum=.25, embedding=embeddings.embed(text),
        )
        uid = db.add_message(host.session_key, "user", text)
        aid = db.add_message(host.session_key, "assistant", reply)
        record_completed(host, SimpleNamespace(concept_shadow=sample), uid, aid, text)
        rec = json.loads(db.execute_fetchone("SELECT receipt FROM concept_selection_shadow "
                                             "WHERE assistant_id=?", (aid,))[0])
        first = next(iter(rec["combined"]), None)
        scores = [round(vector_cosine(sample.embedding, c.payload.embedding), 2) for c in pool]
        result = dict(case=name, first=rec["labels"].get(str(first)), walk=rec["extra_walk"],
                      scores=scores, selected=rec["combined"], live=rec["live"],
                      tokens=rec["estimated_tokens"], budget=rec["budget"],
                      reason=rec["walk_reason"], budget_ok=rec["estimated_tokens"] <= rec["budget"])
        wanted = {c.order for c in live if c.payload.kind == "boundary"}
        if expected:
            wanted.add(expected.order)
        wanted.update(c.order for c in also)
        result["passed"] = (first == (expected.order if expected else None)
                            and result["walk"] == walk
                            and result["budget_ok"]
                            and set(rec["combined"]) == wanted)
        results.append(result)

    pool = [boundary, sketch, quiet, pastry]
    turn("rooftop", "sketch", "In the rooftop sketch, how do I make the far chimney recede?",
         "I'd lighten its shadow.", pool, pool, art, sketch, False)
    turn("incidental detail", "studio", "From my desk the rooftop sketch looks flat. "
         "How should I shade the chimney?", "Try a lighter shadow.",
         pool, pool, desk, sketch, False)
    turn("joke", "evening", "Our moon bakery needs a joke for the menu.", "Lunar croissants?",
         pool, pool, art, pastry, False)
    turn("same subject", "evening", "Tell me more.", "We could offer a crescent special.",
         pool, pool, art, pastry, False)
    turn("bedtime", "evening", "That was fun. I'm ready for sleep, just some quiet company.",
         "I'll settle in beside you.", pool, pool, art, quiet, False)
    turn("discovery", "prints", "How does rinsing a cyanotype print work?",
         "Let's look at the pale areas.", [pastry, quiet], [pastry, quiet], print_seed, rinse, True)
    schedule = candidate("Robin schedules the rehearsal every Friday at noon.")
    gift = candidate("Robin makes handmade gifts and hides a puzzle in the wrapping.")
    weather = candidate("Robin keeps a sketchbook for cloud studies.")
    change = "The Friday rehearsal is scheduled. Look at this handmade gift and its wrapping!"
    turn("shift", "stage", change, "A puzzle in the folds?", [schedule, gift], [schedule, gift],
         art, gift, False)
    turn("unrelated", "stage", "It took an hour to clear the driveway after the snowfall!",
         "That's quite a workout.", [schedule, weather, gift], [schedule, weather],
         art, None, False)
    turn("no callback", "stage", "The rehearsal is over. How do penguins keep warm?",
         "Their feathers trap air.", [schedule, gift], [schedule, gift], art, None, False)
    turn("new question", "stage", "Different topic, which wood floats longest?",
         "Density matters.", [schedule, weather], [schedule, weather], art, None, False)
    turn("protected", "stage", "I bought a packet of marigold seeds.", "What colour?",
         [boundary, usual], [boundary, usual], art, boundary, False)
    turn("return", "stage", "Is there another puzzle in the gift wrapping?",
         "Maybe a little cipher.", [schedule, gift], [schedule, gift], art, gift, False)
    turn("lost thread", "new", "Tell me more.", "Which part?", [gift], [gift], art, None, False)
    turn("paraphrase", "mail", "Do you still collect picture postcards from abroad?",
         "Yes!", [quiet, usual], [quiet, usual], art, usual, False)
    ride = candidate("Robin enjoys repairing bicycles.")
    turn("semantic", "repairs", "I like fixing bikes.", "What are you working on?",
         [ride, schedule], [ride, schedule], art, ride, False)
    stale = candidate("Aiko promised to rehearse the duet tonight.")
    stale.payload.created_at = (timephrase.utcnow() - timedelta(days=3)).isoformat()
    practice = candidate("Robin and Aiko often rehearse a duet before a concert.")
    turn("dated promise", "music", "Shall we rehearse the duet tonight?", "Let's.",
         [stale, practice], [stale, practice], art, practice, False)
    # Controlled pool entry from pattern_comparison_replay, seed 193. This is
    # already available to the comparator, with no change to admission.
    credit = candidate("I value creators' agency to choose their public attribution status",
                       kind="generalization")
    turn("criterion", "programme", "What matters to you in public attribution for the cast?",
         "I'd let each person choose.", [gift, credit], [gift, credit], art, credit, False)
    turn("no preference", "programme", "It goes to print on Tuesday. Blue paper or white?",
         "Which do you like?", [gift, credit], [gift, credit], art, None, False)
    # Repeating the same statement with a different source can waste a slot.
    route = candidate("Robin enjoys the canal walk on Sundays.")
    echo = candidate("Robin enjoys the canal walk on Sundays.", .75)
    access = candidate("The canal walk closes during floods.", .77)
    turn("repeated claim", "canal", "Does Robin enjoy the canal walk on Sundays?",
         "Yes.", [route, echo], [route, echo], art, route, False)
    turn("additional limit", "water", "Does the canal walk close during floods?",
         "Yes.", [route, access], [route, access], art, access, False, also=(route,))
    return results


def main():
    model = "qwen3-embedding:0.6b"
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session,
          TemporaryDirectory(prefix="concept-lead-", dir=scratch) as root):
        session.trust_env = False
        require_local_model(session, BASE, model)
        db = ChatDatabase(Path(root) / "chat.db")
        with closing(db._get_conn()):
            results = replay(db, LocalEmbeddings(session, model))
    print(json.dumps({"embedding": model, "cases": results}, indent=2))
    return 0 if all(case["passed"] for case in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
