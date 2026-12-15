"""Replay curiosity from fictional summaries or saved writing, and a practical interruption."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace

import requests

from app.core.conversation.clock_reading import check_clock
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import CueStore
from app.core.proactive.curiosity_seed_worker import CuriositySeedWorker
from app.core.session.inner_life_part3 import InnerLifePart3Mixin
from scripts.live_scenarios import require_local_model
from scripts.opinion_replay import OpinionReplayClient
from scripts.story_perspective_replay import BASE


SOUND = "A pair of footsteps echoed down the empty station."
CUP = "A second cup sat on the empty bench."
LOUD = "The footsteps boomed off the station walls."

CARDS = ("Mira found three handwritten biscuit recipes in an archive. Two give baking times "
         "in minutes. The third says to wait until you smell butter from the hallway.")
GUIDES = ("Mira compared three trail guides. Two mark each bend with a distance. "
          "The last uses a drawing of a tree at every turn.")
SUMMARY_CASES = (
    ("trail", GUIDES, "the reason for switching to pictures is open"),
    ("trail explained", GUIDES + " The author used pictures because the walkers couldn't "
     "read numbers.", "the author's reason is known"),
    ("trail alike", "All three trail guides show a drawing of a tree at every turn.",
     "no difference between guides"),
    ("unsigned", CARDS, "the intended reader or the unusual sensory cue could be interesting"),
    ("dedication", CARDS + " A note on the back identifies the intended reader as Kit.",
     "Kit is the known reader; the choice of a scent cue remains open"),
    ("explained", CARDS + " The writer explains that Kit, the intended reader, had no clock "
     "in the kitchen, so smell was the cue.", "reader and reason are both settled"),
    ("uniform", "Mira found three handwritten biscuit recipes in an archive. All three tell "
     "the reader to wait until you smell butter from the hallway.", "no exceptional card"),
    ("station log", "Mira described three station logs. Two use clock times; one uses bells. "
     "The cover names the intended reader as the night porter.",
     "the reader is known; the reason for the bells remains open"),
)


def summary_replay(session, client, model):
    from scripts.companion_pattern_replay import LocalEmbeddings

    embedding_model = "qwen3-embedding:0.6b"
    require_local_model(session, BASE, embedding_model)
    embeddings = LocalEmbeddings(session, embedding_model)
    empty_graph = SimpleNamespace(topic_clusters=lambda: [], best_match=lambda vec: (0.0, None))
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    moment = datetime(2026, 6, 4, 12, tzinfo=timezone.utc)
    with TemporaryDirectory(dir=scratch) as tmp, timephrase.scoped_now(lambda: moment):
        for case, summary, expected in SUMMARY_CASES:
            db = ChatDatabase(Path(tmp) / f"{case}.db")
            with closing(db._get_conn()):
                store = CueStore(db)
                worker = CuriositySeedWorker(
                    cue_store_provider=lambda store=store: store, topic_graph=empty_graph,
                    embedder=embeddings, ollama=client, chat_model=model, cancel_event=Event(),
                    agent_settings=SimpleNamespace(), memory_settings=SimpleNamespace(),
                    rolling_summary_provider=lambda summary=summary: summary,
                    user_display_name_provider=lambda: "Mira")
                client.raw_read = ""
                result = worker.run()
                if not client.raw_read or client.last_usage.done_reason != "stop":
                    raise RuntimeError(f"Incomplete worker replay for {case}: {result}")
                stored = [row.payload for row in store.pending("curiosity_seed", now=moment)]
                print(json.dumps(dict(case=case, expected=expected, result=result,
                                      raw=client.raw_read, stored=stored)), flush=True)


def station_item(second):
    revisions = []
    for index, passage in enumerate([SOUND, second] if second else [SOUND], 1):
        revisions.append(dict(author="aiko", mode="creative_fiction", revision=index,
                              at=f"2026-06-0{index}T12:00:00Z", title="Empty Station",
                              text=passage,
                              text_sha256=hashlib.sha256(passage.encode()).hexdigest()))
    return SimpleNamespace(id=17, state=dict(creation_schema=1, revisions=revisions,
                                             plan="Maybe try a second cup."))


def stored_drafts_replay(session, client, model):
    """Run the full worker and inspect what reached its shelf from held-out drafts."""
    from app.core.proactive.cue_quality import seed_usable
    from app.core.world import idle_creations, writing_practice
    from app.core.world.world_store import WorldStore
    from scripts.companion_pattern_replay import LocalEmbeddings

    title = "The Last Crossing"
    original = "The ferry bell rang over the empty slipway."
    endings = (("object", "A single wet ticket clung to the iron rail."),
               ("silence", "The harbor fell silent. A rope slipped into the water."),
               ("sound", "The ferry bell rattled twice and fell silent."),
               ("spacing", "The quay   was empty. A torn sail fluttered over the gate."),
               ("plan", None))
    moment = datetime(2026, 6, 4, 12, tzinfo=timezone.utc)
    graph = SimpleNamespace(topic_clusters=lambda: [], best_match=lambda _: (0.0, None))
    embedding_model = "qwen3-embedding:0.6b"
    require_local_model(session, BASE, embedding_model)
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as root, timephrase.scoped_now(lambda: moment):
        mismatches = []
        for case, ending in endings:
            path = Path(root) / f"{case}.db"
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(WorldStore(path)) as world:
                world.seed_default()
                receipt = idle_creations.save_draft(world, idle_creations.CreationDraft(
                    title, "short_scene", ("The quay was empty. " if case == "spacing" else "")
                    + original), now=moment - timedelta(days=1),
                    location_id=None)
                item = world.get_item(receipt["item_id"])
                if ending:
                    revision = idle_creations.parse_draft(
                        dict(item_id=item.id, base_revision=1, title=title,
                             form="short_scene", text=ending), [item])
                    assert revision is not None
                    assert idle_creations.save_draft(world, revision, now=moment, location_id=None)
                store = CueStore(db)
                summary = "" if ending else "Aiko considered trying a wet ticket in the ending."
                worker = CuriositySeedWorker(
                    cue_store_provider=lambda store=store: store, topic_graph=graph,
                    embedder=LocalEmbeddings(session, embedding_model), ollama=client,
                    chat_model=model, cancel_event=Event(), agent_settings=SimpleNamespace(),
                    memory_settings=SimpleNamespace(), clock=lambda: moment,
                    writing_items_provider=world.list_items,
                    rolling_summary_provider=lambda s=summary: s,
                    assistant_display_name_provider=lambda: "Aiko",
                    user_display_name_provider=lambda: "Robin")
                client.raw_read = ""
                result = worker.run()
                assert client.raw_read and client.last_usage.done_reason == "stop", result
                contrast = writing_practice.recent_revision_contrast(world.list_items())
                samples = []
                for row in store.pending("curiosity_seed", now=moment):
                    proof = row.payload["quality"].get("drafts")
                    samples.append(dict(question=row.payload["prompt_text"], proof=proof))
                    if proof:
                        assert contrast and seed_usable(row.payload) and proof["title"] == title
                        assert proof["before"]["ref"] != proof["after"]["ref"]
                        assert proof["before"]["quote"] and proof["after"]["quote"]
                        for version in ("before", "after"):
                            assert proof[version]["ref"] == contrast[version]["ref"]
                            assert proof[version]["quote"] in contrast[version]["passage"]
                print(json.dumps(dict(case=case, result=result, stored=samples)), flush=True)
                assert not result.get("errored") and not result.get("skipped")
                if case == "spacing":
                    assert contrast["before"]["passage"] == original, contrast
                    assert "sail" in contrast["after"]["passage"], contrast
                if any(sample["proof"] for sample in samples) != bool(ending):
                    mismatches.append(case)
                    print(json.dumps(dict(case=case, rejected_output=client.raw_read)), flush=True)
        if mismatches:
            raise SystemExit(f"Unexpected writing evidence in {mismatches}")


def curiosity_context(seed):
    row = SimpleNamespace(subject=seed["topic"], payload={
        **seed, "quality": {"drafts": seed["drafts"], "useful_because": seed["useful_because"]}})
    offers = iter((row, None))
    host = SimpleNamespace(_settings=SimpleNamespace(agent=SimpleNamespace()),
                           _question_balance_suppressed=lambda: False,
                           take_pool_cue=lambda *args, **kwargs: next(offers))
    block = InnerLifePart3Mixin._render_curiosity_seeds_block(host)
    path = Path(__file__).resolve().parents[1] / "data/persona/conditional_handling.txt"
    sections = path.read_text(encoding="utf-8")
    handling = sections.split("Quiet curiosity:\n", 1)[1].split("\n\n", 1)[0]
    return "You are Aiko, a friendly companion.\n" + block + "\n" + handling


def ask(client, model, context, text, history=(), *, guided=True, num_predict=160):
    reading = check_clock(text, tuple(turn[1] for turn in history)) if guided else None
    if reading and reading.reply:
        return reading.reply
    guidance = reading.guidance if reading else ""
    messages = [{"role": "system", "content": context + ("\n" + guidance if guidance else "")},
                *({"role": role, "content": content} for role, content in history),
                {"role": "user", "content": text}]
    return "".join(client.chat_stream(messages, model=model, options={
        "num_ctx": 8192, "num_predict": num_predict, "temperature": 0.2}))


def replies(client, model, seed):
    context = curiosity_context(seed)
    for case, text in (
        ("lingering", "I loved how crowded that empty room felt in the film. A single glass "
         "was enough to make me feel someone had just left."),
        ("practical", "The programme lists the film at 18:15. What time does it start?"),
    ):
        print(json.dumps({"case": case, "reply": ask(client, model, context, text)}), flush=True)


def sharing_replay(client, model):
    """Compare forwarding the same fictional seed under the old and current initiative route."""
    from app.core.conversation.cue_wants import seed_direction
    from app.core.conversation.initiative_director import render_block
    from app.core.proactive.curiosity_answer import hold_seed_for_turn
    from app.core.proactive.curiosity_seed_worker import _draft_sources
    from app.core.world import idle_creations, writing_practice
    from app.core.world.world_store import WorldStore

    moment = datetime(2026, 6, 4, 12, tzinfo=timezone.utc)
    title = "After the Fair"
    before = "The last canvas awning snapped shut over the empty stall."
    after = "A chalk ring stayed where the carousel had been."
    question = "What would the empty fairground sound like after the carousel left?"
    value = "Consider which ending leaves room for the reader."
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as directory:
        for case, text in (
            ("revision", "I love endings where a place tells you what's missing. "
             "Have you tried that in your own writing?"),
            ("uninvited", "The last shot was just two dents in a rug where a piano used to be. "
             "I think that said more than another scene with the pianist would have."),
            ("pivot", "They picked my design for the museum lanyard! "
             "Can I tell you how I found out?"),
            ("plan", "Did you ever put that carousel idea in the ending? What did you write?"),
        ):
            path = Path(directory) / f"{case}.db"
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(WorldStore(path)) as world:
                world.seed_default()
                receipt = idle_creations.save_draft(world, idle_creations.CreationDraft(
                    title, "short_scene", before), now=moment - timedelta(days=1), location_id=None)
                item = world.get_item(receipt["item_id"])
                if case != "plan":
                    revision = idle_creations.parse_draft(
                        {"item_id": item.id, "base_revision": 1, "title": title,
                         "form": "short_scene", "text": after}, [item])
                    assert idle_creations.save_draft(world, revision, now=moment, location_id=None)
                contrast = writing_practice.recent_revision_contrast(world.list_items())
                assert bool(contrast) == (case != "plan")
                why = before + " | " + after
                drafts = _draft_sources(why, contrast) if contrast else None
                assert bool(drafts) == bool(contrast)
                row = SimpleNamespace(payload={"prompt_text": question, "why": why,
                    "quality": {"version": 1, "drafts": drafts, "useful_because": value}},
                    subject=title, text=question)
                for guided in (False, True):
                    context = "You are Aiko, chatting with Robin. Speak naturally."
                    if drafts and not (guided and hold_seed_for_turn(row, text)):
                        direction = (seed_direction(row)[0] if guided else
                                     f"{question}\nConnection: {why}\nWhat it could add: {value}")
                        context += "\n" + render_block(direction, user_display_name="Robin",
                                                        optional_goal=guided)
                    elif not drafts:
                        saved = world.get_item(item.id).state["revisions"][-1]
                        context += (f"\nYour only saved ending in {title!r}: {saved['text']!r}. "
                                    "You were considering trying a carousel image.")
                    reply = ask(client, model, context, text, num_predict=512)
                    if client.last_usage.done_reason != "stop":
                        raise RuntimeError(f"Incomplete reply for {case}")
                    print(json.dumps(dict(case=case, guided=guided, reply=reply)), flush=True)


def clock_replies(client, model):
    # Fix the cue from the original trial so the two arms differ only in reply guidance.
    context = curiosity_context({
        "topic": "The Echoing Station",
        "prompt_text": "If those footsteps had stopped right after the first cup appeared, "
                       "what would the silence sound like?",
        "why": SOUND + " | " + CUP,
        "useful_because": "This explores how a shift from motion to stillness alters the "
                          "atmosphere without needing new objects.",
        "drafts": {"title": "Empty Station", "before": {"quote": SOUND}, "after": {"quote": CUP}},
    })
    cases = (
        ("film", (), "The programme lists the film at 18:15. What time does it start?", "18:15"),
        ("evening", (), "The ferry sails at 21:47. What is that in 12-hour time?", "9:47 PM"),
        ("morning", (), "My ticket uses a 24-hour clock and says 07:05. Is that AM or PM?",
         "7:05 AM"),
        ("noon", (), "The 24-hour listing says 12:00. What is that in 12-hour time?", "12 PM"),
        ("midnight", (), "The bus leaves at 00:24. Is that AM or PM?", "12:24 AM"),
        ("unknown period", (), "The slip just says '6:15'. Is that AM or PM?", "unknown"),
        ("follow-up", (("user", "Doors open at 17:10 and the music starts at 19:40."),
                       ("assistant", "I'll listen for the opening number.")),
         "What time does the music start again?", "19:40"),
        ("other event", (), "The ticket gives doors at 17:10. What time does the music start?",
         "unknown"),
    )
    for name, history, text, expected in cases:
        for guided in (False, True):
            reply = ask(client, model, context, text, history, guided=guided)
            print(json.dumps(dict(case=name, guided=guided, expected=expected, reply=reply)),
                  flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--clock", action="store_true", help="Compare clock replies with one cue")
    modes.add_argument("--summaries", action="store_true", help="Compare quiet curiosity seeds")
    modes.add_argument("--sharing", action="store_true", help="Compare forwarded writing cues")
    modes.add_argument("--stored-drafts", action="store_true", help="Inspect full worker output")
    parser.add_argument("--seed", type=int, default=67)
    args = parser.parse_args()
    model = "baytout3/qwen3.5-uncensored:9b"
    with requests.Session() as session:
        session.trust_env = False
        require_local_model(session, BASE, model)
        client = OpinionReplayClient(session, model, args.seed)
        if args.stored_drafts:
            stored_drafts_replay(session, client, model)
            return
        if args.sharing:
            sharing_replay(client, model)
            return
        if args.summaries:
            summary_replay(session, client, model)
            return
        if args.clock:
            clock_replies(client, model)
            return
        for name, second in (("object", CUP), ("sound", LOUD), ("plan", None)):
            item = station_item(second)
            worker = CuriositySeedWorker(
                cue_store_provider=lambda: None, topic_graph=None, embedder=None,
                ollama=client, chat_model=model, cancel_event=Event(),
                agent_settings=SimpleNamespace(), memory_settings=SimpleNamespace(),
                clock=lambda: datetime(2026, 6, 4, 12, tzinfo=timezone.utc),
                writing_items_provider=lambda item=item: [item],
                assistant_display_name_provider=lambda: "Aiko",
                user_display_name_provider=lambda: "Mira")
            client.raw_read = ""
            seeds = worker._call_llm(persona_text="", summary_text="", cluster_text="",
                                     active_text="")
            print(json.dumps({"case": name, "seeds": seeds, "raw": client.raw_read}), flush=True)
            if name == "object" and seeds:
                replies(client, model, seeds[0])


if __name__ == "__main__":
    main()
