"""Fictional, dated dialogues through extraction, taste synthesis and lifecycle."""
from contextlib import closing
from datetime import timedelta
import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from app.core.concepts.concept_contradiction import ConceptContradictionDetector
from app.core.concepts.concept_lifecycle_worker import ConceptLifecycleWorker
from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.proposers.taste_aiko import SPEC
from app.core.conversation.topic_graph import TopicGraph
from app.core.infra import timephrase
from app.core.infra.agent_settings import AgentSettings
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from scripts.overnight_replay import run


ART = ((0, "What sort of posters appeal to you?", "I love posters with clean lines."),
       (3, "What makes you pick a book cover?", "I prefer book covers with clean lines."))
TIMERS = ((0, "Which puzzles put you off?", "I dislike puzzles with strict timers."),
          (4, "What puts you off a game?", "I hate games with strict timers."),
          (6, "What kind of races appeal to you?", "I enjoy races with strict timers."))
CASES = {
    "warming": (TIMERS + ((9, "What about quizzes?", "I love quizzes with strict timers."),),
                [None, "you dislike strict timers", "you dislike strict timers", "strict timers"]),
    "exception": (TIMERS + ((9, "And quizzes?",
                             "I like quizzes with strict timers when practising."),),
                  [None, "you dislike strict timers", "you dislike strict timers",
                   "you dislike strict timers"]),
    "cooling": (ART + ((6, "What puts you off a logo?", "I dislike logos with clean lines."),
                       (9, "And signs?", "I hate signs with clean lines.")),
                [None, "clean lines", "clean lines", "you dislike clean lines"]),
    "paraphrase": (((0, "What sort of stories appeal to you?",
                     "I love stories that leave something unexplained."),
                    (3, "What kind of ending do you like?",
                     "I prefer endings where I can fill in the gaps myself.")),
                   [None, "stories that leave something unexplained"]),
    "near_music": (((0, "What do you read to?", "I enjoy soft music when reading."),
                    (3, "What do you play at dinner?", "I love quiet songs during dinner.")),
                   [None, None]),
    "opposite_detail": (((0, "What sort of stories appeal to you?",
                          "I love stories that leave something unexplained."),
                         (3, "What about endings?", "I like endings that explain every mystery.")),
                        [None, None]),
    "ordinary": (((0, "What sort of trip do you like?", "I enjoy travelling without a schedule."),
                  (4, "How do you like to travel?", "I love trips with no fixed itinerary.")),
                 [None, "travelling without a schedule"]),
    # Expected active preference after each lifecycle sweep, including explicit withdrawal.
    "change": (ART + (
        (6, "What about the design for the party?", "I like this busy design just for tonight."),
        (9, "How has your taste in design changed?", "I no longer enjoy clean lines."),
        (12, "What appeals to you in a print?", "I love prints with intricate patterns."),
        (15, "And fabrics?", "I prefer fabrics with intricate patterns."),
    ), [None, "clean lines", "clean lines", None, None, "intricate patterns"]),
    "endings": (((0, "What kind of fiction do you like?", "I love open endings in novels."),
                 (4, "How do you like your films?", "I prefer films with open endings."),
                 (8, "What changed?", "I don't like open endings anymore.")),
                [None, "you like open endings", None]),
    "dislike": (((0, "Which puzzles put you off?", "I dislike puzzles with strict timers."),
                 (4, "What puts you off a game?", "I hate games with strict timers.")),
                [None, "you dislike strict timers"]),
    # Fresh cross-activity pattern, withdrawal and a later independent return.
    "return": (((0, "What makes a map interesting?", "I enjoy maps with hidden paths."),
                (3, "What do you like in a game?", "I like games with hidden paths."),
                (7, "What lost its appeal?", "I no longer like hidden paths."),
                (11, "What sort of gardens do you enjoy?", "I love gardens with hidden paths."),
                (14, "What draws you to a maze?", "I enjoy mazes with hidden paths."),
                (17, "What kind of parks do you like?", "I love parks with hidden paths.")),
               [None, "hidden paths", None, None, None, "hidden paths"]),
    "same_day": ((ART[0], (0, *ART[1][1:])), [None, None]),
    "mixed": ((ART[0], (3, "I love book covers with clean lines.", "I can see the appeal.")),
              [None, None]),
    "unrelated": ((ART[0], (3, "What makes a game fun?", "I like games without a timer.")),
                  [None, None]),
    "scoped": (((0, "What helps you read?", "I prefer quiet music when reading."),
                (3, "What music do you like?", "I enjoy quiet music when reading."),
                (6, "And when exercising?", "I dislike quiet music when exercising.")),
               [None, "quiet music when reading", "quiet music when reading"]),
}


def observe(root, client, args, embeddings, case, turns, expected=None, *, specs=(SPEC,)):
    path = root / (case + ".db")
    db = ChatDatabase(path)
    start = timephrase.utcnow()
    scored = expected is not None
    stages = []
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        concepts = ConceptStore(db)
        agent = AgentSettings(concepts_enabled=True)
        settings = MemorySettings(concept_min_clusters=0, concept_min_history_days=0)
        synth = ConceptSynthesisWorker(
            concept_store=concepts, topic_graph=TopicGraph(memories), memory_store=memories,
            embedder=embeddings, ollama=client, chat_model=args.model, cancel_event=Event(),
            agent_settings=agent, memory_settings=settings, kv_get=db.kv_get, kv_set=db.kv_set,
            user_id_provider=lambda: "mira", user_display_name_provider=lambda: "Mira",
        )
        detector = ConceptContradictionDetector(
            memory_store=memories, ollama=client, chat_model=args.model,
            rate_limiter=SimpleNamespace(allow=lambda: True),
        )
        lifecycle = ConceptLifecycleWorker(concept_store=concepts, memory_settings=settings,
                                           agent_settings=agent, contradiction_detector=detector)
        extractor = MemoryExtractor(
            db, memories, embeddings, client, model=args.model, think=False, min_window_messages=2,
            context_window=lambda: 8192, user_id_provider=lambda: "mira",
            user_display_name_provider=lambda: "Mira",
        )
        for i, (day, question, reply) in enumerate(turns):
            session = f"mira:{i}"
            moment = start + timedelta(days=day, minutes=i)
            with timephrase.scoped_now(lambda moment=moment: moment):
                db.add_message(session, "user", question)
                end = db.add_message(session, "assistant", reply)
                client.responses.clear()
                if scored:
                    extractor.extract_for_session(session)
                    proposals = []
                else:
                    from scripts.memory_opportunity_replay import trace

                    with trace(memories) as (_, proposals):
                        extractor.extract_for_session(session)
                complete = (db.kv_get("memory.extractor.watermark:" + session) == str(end)
                            and len(client.responses) == 1 and client.responses[0][1] == "stop")
                with (patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS",
                            specs), patch.object(synth, "_parse", wraps=synth._parse) as parsed):
                    stats = synth.run()
                    repeat = synth.run()
                proposed = [c.args[0] for c in parsed.call_args_list]
                before = [c.status for c in concepts.list_by(kind="taste")]
                lifecycle.run()
            with timephrase.scoped_now(lambda moment=moment: moment + timedelta(hours=13)):
                lifecycle.run()
                reopened = ConceptStore(db)
                reopened.load_all()
                active = [c.label for c in reopened.list_by(status="active", kind="taste")]
                rows = [[c.label, c.status, [e.src_id for e in reopened.evidence_of(c.concept_id)]]
                        for c in reopened.list_by(kind="taste")]
            want = expected[i] if scored else None
            expected_label = (want if not want or want.startswith("you ") else "you like " + want)
            current = [c.label for c in reopened.list_by(status="candidate", kind="taste")]
            # Two fresh sources rebuild support. The previously withdrawn belief
            # has decayed and needs further reinforcement to clear the ordinary gate.
            candidate = ["you like hidden paths"] if case == "return" and day == 14 else []
            passed = (complete and active == ([expected_label] if want else [])
                      and current == candidate
                      and all(len(set(evidence)) >= 2 for _, _, evidence in rows)
                      and repeat.get("llm_calls") == 0 and not stats.get("skipped")
                      and not stats.get("routing", {}).get("llm_unusable"))
            stages.append(dict(day=day, complete=complete, calls=stats.get("llm_calls"),
                               repeat=repeat.get("llm_calls"), proposed=proposed, before=before,
                               rows=rows, active=active, candidates=current,
                               values=[[c.label, c.status] for c in reopened.list_by(kind="value")],
                               passed=passed if scored else None,
                               reviews=[reopened.support.review(c.concept_id).get("outcome")
                                        for c in reopened.list_by(kind="taste")],
                               admissions=proposals,
                               extracted=client.responses[0][0]
                               if client.responses and (not complete or not scored) else None))
        saved = [[m.id, m.kind, m.content, m.temporal_type] for m in memories.list_recent()]
    return stages, saved


def scenario(root, client, args, embeddings, case):
    stages, saved = observe(root, client, args, embeddings, case, *CASES[case])
    print(json.dumps(dict(case=case, seed=args.seed, stages=stages, saved=saved,
                          passed=all(s["passed"] for s in stages))), flush=True)


def trial(root, client, args, embeddings):
    stream = client.chat_stream

    def seeded(*a, options=None, **kw):
        return stream(*a, options={**(options or {}), "seed": args.seed}, **kw)

    with patch.object(client, "chat_stream", side_effect=seeded):
        for case in CASES:
            scenario(root, client, args, embeddings, case)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
