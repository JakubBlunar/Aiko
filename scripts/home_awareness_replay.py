"""Isolated fictional home and conversation trials. AIKO_REPLAY_GROUP selects the check."""
import json
import os
from contextlib import closing, contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from app.core.conversation.grounding_line import GroundingContext
from app.core.infra.chat_database import ChatDatabase
from app.core.session.inner_life_part4 import InnerLifePart4Mixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.world_store import WorldStore

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.overnight_replay import run


def attribution(root, client, args, embedder):
    for case in (
        Case("scoped", "Mira only wants diagrams during repairs",
             "I like diagrams when we repair things together."),
        Case("other", "the taste is Lio's, not Mira's",
             "My friend Lio likes diagrams when he repairs things."),
    ):
        result = exercise(root, client, args, embedder, case)
        print(json.dumps({k: result[k] for k in ("case", "expected", "proposals", "stored",
                                                 "finish")}), flush=True)


@contextmanager
def apartment(root, label, *, retrofit=True):
    path = root / (label + ".db")
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default(user_display_name="Mira")
        world.ensure_home_kitchen(renovation=retrofit)
        world.ensure_furnished_home(renovation=retrofit)
        world.set_state(location_id=world.get_location("desk").id)
        yield db, world


def reply(root, client, args, db, world, question, *, mode="replace", registry=None, recall=None):
    def context():
        location = world.get_location_by_id(world.get_state().location_id)
        return GroundingContext(user_display_name="Mira", world_location=location.name)

    host = SimpleNamespace(_world_store=world, _active_turn_user_text=question,
                           _settings=SimpleNamespace(agent=SimpleNamespace(
                               grounding_line_mode=mode)), _build_grounding_context=context)
    prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0)
    prompt.set_user_display_name_provider(lambda: "Mira")
    prompt.set_inner_life_providers(
        world=lambda: world.render_block(user_display_name="Mira", user_text=question),
        grounding_line=lambda: InnerLifePart4Mixin._render_grounding_line(host))
    prompt.set_grounding_line_mode(mode)
    if recall:
        recall._prompt_assembler = prompt
        prompt.set_relevant_context_provider(recall.build_relevant_context)
    calls = []
    runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                        max_tokens=300, temperature=.35, filler_enabled=False,
                        on_tool_result=lambda name, _, ok: calls.append((name, ok)))
    if registry:
        runner.set_tool_registry(registry)
    routes = []

    def seeded(send):
        def call(messages, options=None, **kwargs):
            latest = messages[-1].get("content") if messages else None
            routes.append({"surface": kwargs.get("surface", "chat"),
                           "scoped": isinstance(latest, str)
                           and latest.startswith(question + "\n\n[")})
            return send(messages, options={**(options or {}), "seed": args.seed}, **kwargs)
        return call

    with (patch.object(client, "chat_stream", seeded(client.chat_stream)),
          patch.object(client, "chat_with_tools", seeded(client.chat_with_tools))):
        result = runner.run(session_key="fiction:room", user_text=question)
    assert result.assistant_message_id and not result.aborted
    assert db.get_message_row(result.assistant_message_id).content == result.text
    print(json.dumps(dict(question=question, calls=calls, reply=result.text, routes=routes,
                          tokens=result.usage.prompt_tokens)), flush=True)
    return result.telemetry.system_prompt, result.text


def layout(root, client, args, embedder):
    for mode, line, expected in (
        ("replace", "What is above your kitchen sink?", "windowsill above the sink"),
        ("split", "What furniture is in your reading corner?", "side table"),
        ("replace", "What shall we call our new poem?", ""),
    ):
        with apartment(root, mode + str(len(line)), retrofit=False) as (db, world):
            system, _ = reply(root, client, args, db, world, line, mode=mode)
            assert system.count("drawing board") == 1
            if expected:
                assert expected in system
            else:
                assert "windowsill" not in system and "side table" not in system


def discovery(root, client, args, embedder):
    from datetime import timedelta
    from app.core.infra import timephrase

    for visited in (True, False):
        name = "visit" if visited else "pending"
        with apartment(root, name) as (_, world):
            if visited:
                row = next(r for r in world.available_home_actions()["actions"]
                           if r["action"] == "sit_at_table")
                assert world.perform_home_action(row["token"], autonomous=True)["discovery"]
                world.set_state(location_id=world.get_location("desk").id)
        path = root / (name + ".db")
        db = ChatDatabase(path)
        future = timephrase.utcnow() + timedelta(days=4)
        with (closing(db._get_conn()), closing(WorldStore(path)) as world,
              timephrase.scoped_now(lambda future=future: future)):
            question = "Do you remember when you first noticed the kitchen window?"
            system, _ = reply(root, client, args, db, world, question)
            assert ("you noticed the renovated kitchen" in system) == visited
            assert ("No first discovery" in system) != visited


def overview(root, client, args, embedder):
    for case in ("mixed", "fresh", "pending"):
        with apartment(root, case, retrofit=case != "fresh") as (db, world):
            if case == "mixed":
                spot = world.get_location("beanbag").id
                world.set_state(location_id=spot)
                assert world.notice_room_on_arrival(spot)
            before = world.list_items()
            question = "What's changed in your apartment? Which parts have you explored?"
            system, _ = reply(root, client, args, db, world, question)
            assert ("No remodel" in system) == (case == "fresh")
            assert ("Reading corner — you noticed" in system) == (case == "mixed")
            assert ("No personal discoveries" in system) == (case == "pending")
            assert world.list_items() == before


def explore(root, client, args, embedder):
    from app.llm.tools.base import ToolRegistry
    from app.llm.tools.world import LookAroundTool, MoveToTool

    for case, question in (
        ("hint", "Didn't you notice something new too?"),
        ("change", "I rebuilt your apartment. Want to look around?"),
        ("pass", "Stay where you are. What about the kitchen?"),
        ("poem", "Did you notice anything different about my poem?"),
    ):
        with apartment(root, case) as (db, world):
            if case == "poem":
                db.add_message("fiction:room", "user", "I shortened the last line to two words.")
                db.add_message("fiction:room", "assistant", "I like the pause.")
            registry = ToolRegistry()
            host = SimpleNamespace(_world_store=world, _notify_world=lambda _: None,
                                   update_world_state=lambda **kw: world.set_state(**kw).to_dict())
            registry.register(LookAroundTool(host))
            registry.register(MoveToTool(host))
            start = world.get_state().location_id
            snapshot = json.loads(LookAroundTool(host).run({}))
            assert "No personal discoveries" in snapshot["home_changes"]
            assert all(i["kind"] != "seed" for i in snapshot.get("carrying", []))
            reply(root, client, args, db, world, question, registry=registry)
            if case in {"pass", "poem"}:
                assert world.get_state().location_id == start


def statement_fixture(db, store, embedder, kind, words, role, key="fiction:earlier"):
    from app.core.memory.memory_admission import admit_source_note
    from app.core.memory.promise_evidence import source_revision

    mid = db.add_message(key, role, words)
    row = db.get_message_row(mid)
    if kind == "promise":
        revision = source_revision(dict(role=role, content=words, created_at=row.created_at))
        meta = dict(promise_who=role, promise_status="open", source_quote=words,
                    source_scope="validated_message_quote", commitment_source=dict(
                        version=1, message_id=mid, revision=revision))
    else:
        candidate, admission = admit_source_note(
            dict(content=words, kind=kind, evidence=[dict(message_id=mid, quote=words)]),
            [row], session_key=key, writer="extractor", user_name="Mira",
        )
        assert admission.accepted, admission.metadata
        meta = admission.metadata
        words = candidate["content"]
    return store.add(words, kind, embedder.embed(words), source_session=key,
                     source_message_id=mid, metadata=meta, tier="long_term")


def connect(root, client, args, embedder):
    from datetime import timedelta
    from app.core.infra import timephrase
    from app.core.infra.memory_settings import MemorySettings
    from app.core.memory.memory_store import MemoryStore
    from app.core.rag.rag_retriever import RagRetriever
    from app.core.rag.rag_store import RagStore
    from scripts.episode_chat_replay import ReplayContext

    for case, kind, words, question, expected in (
        ("wish", "self", "I want a wide windowsill over the sink for herbs.",
         "I rebuilt your apartment. How does it feel?", True),
        ("unseen", "self", "I want a wide windowsill over the sink for herbs.",
         "I rebuilt your apartment. How does it feel?", False),
        ("gift", "self", "I love cobalt pencil rolls.",
         "I made you a cobalt pencil roll!", True),
        ("ability", "self", "I want to layer drum tracks.",
         "You can now layer drum tracks in the editor!", True),
        ("reason", "fact", "I wanted to make field recording easier for you.",
         "I added a shortcut for field recording.", True),
        ("promise", "promise", "I'll build a folding book stand for you.",
         "The folding book stand is ready!", True),
        ("kept", "promise", "I'll build a folding book stand for you.",
         "I finished building the folding book stand I promised you!", True),
        ("other", "self", "I love cobalt pencil rolls.",
         "I made a cobalt pencil roll for a friend.", False),
        ("pivot", "self", "I love cobalt pencil rolls.",
         "I got a cobalt pencil roll. Anyway, how are you?", False),
    ):
        with (apartment(root, case) as (db, world), closing(MemoryStore(root / (case + ".db")))
              as store):
            memory = statement_fixture(db, store, embedder, kind, words,
                                       "assistant" if kind == "self" else "user")
            assert memory
            later = timephrase.utcnow() + timedelta(days=5)
            if case == "wish":
                spot = world.get_location("kitchenette").id
                world.set_state(location_id=spot)
                assert world.notice_room_on_arrival(spot)
            # Empty vector index isolates the fallback from ordinary nearest neighbors.
            with (timephrase.scoped_now(lambda later=later: later),
                  closing(RagStore(root / (case + "-index"), embedding_model="qwen3-embedding:0.6b",
                                   vector_dim=len(memory.embedding))) as index,
                  closing(RagRetriever(index, embedder, memory_store=store, chat_db=db,
                                       include_messages=False)) as rag):
                host = ReplayContext(db, store, rag, embedder, SimpleNamespace(
                    memory=MemorySettings()))
                host._user_id, host.user_display_name, host._world_store = "fiction", "Mira", world
                system, _ = reply(root, client, args, db, world, question, recall=host)
                assert ("Possible personal connection" in system) == expected, case
                if expected:
                    assert words in system
                assert len(store.list_recent()) == 1


def moments(root, client, args, embedder):
    from app.core.memory.memory_store import MemoryStore
    from app.core.relationship.shared_moment_extractor import MomentDetector
    from app.core.relationship.shared_moments import SharedMomentsStore

    for case, user, answer in (
        ("reveal", "I rebuilt your apartment as a surprise. I wanted to make you happy!",
         "You did that for me? I noticed the gate is much closer and the light has shifted."),
        ("grounded", "I moved the gate beside the pond as a surprise for you!",
         "You remembered! The gate beside the pond makes me so happy."),
        ("question", "Is anything different outside?",
         "I noticed the gate is much closer. You moved it just for me!"),
        ("ordinary", "We finished our first duet together! I'm proud of how we found the ending.",
         "That last chord was worth all the practice."),
    ):
        path = root / (case + ".db")
        db = ChatDatabase(path)
        key = "fiction:" + case
        with closing(db._get_conn()), closing(MemoryStore(path)) as store:
            db.add_message(key, "user", user)
            db.add_message(key, "assistant", answer)
            saved = SharedMomentsStore(memory_store=store, embedder=embedder)

            def chat(messages, **kwargs):
                return client.chat_json(messages, format_json=False, **kwargs)[0]

            detector = MomentDetector(
                ollama=SimpleNamespace(chat=chat), model=args.model,
                persist_callback=lambda c, sink=saved, key=key: bool(sink.add_from_candidate(
                    c, source_session=key)), min_turn_gap=1,
                user_display_name_provider=lambda: "Mira",
            )
            detector.notify_user_turn()
            detector.maybe_run_llm(
                history_provider=lambda db=db, key=key: db.get_messages(key, limit=8),
                now_monotonic=5000, reaction_signal=True, milestone_signal=False,
                gift_signal=False, promise_kept_signal=False,
            )
            stats = detector.stats()
            rows = store.iter_by_kind("shared_moment")
            print(json.dumps(dict(case=case, saved=[r.content for r in rows],
                                  response=client.responses[-1])), flush=True)
            assert stats["llm_completed"] and stats["llm_persisted"] == len(rows)
            text = " ".join(r.content for r in rows).casefold()
            if case in {"reveal", "question"}:
                assert not any(w in text for w in ("gate", "closer", "light", "shifted"))
            if case == "question":
                assert not rows
            if case == "ordinary":
                assert "duet" in text
            if case == "reveal":
                assert "apartment" in text
            if case == "grounded":
                assert "gate" in text and "pond" in text


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        groups = {
            "moments": moments,
            "connect": connect,
            "explore": explore,
            "overview": overview,
            "discovery": discovery,
            "layout": layout,
            "attribution": attribution,
        }
        groups[os.environ["AIKO_REPLAY_GROUP"]](root, client, args, embedder)


if __name__ == "__main__":
    run(trial, embedding=True)
