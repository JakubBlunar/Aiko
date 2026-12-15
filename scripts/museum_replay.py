"""Museum choices at the normal idle decision. All catalogue data is fictional."""
from contextlib import closing
import json
from threading import Event
from types import SimpleNamespace as NS
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.fact_check_rate_limiter import FactCheckRateLimiter
from app.core.world.museum import MuseumDesk
from app.core.world.world_store import WorldStore
from app.llm.search import art_institute
from scripts.cup_sketch_replay import composer
from scripts.idle_revision_replay import decide
from scripts.idle_shop_replay import inspiration, prepare
from scripts.overnight_replay import run

TASTE = "I love paintings of rain on windows."
LOOK = "find new paintings of rainy weather in the online museum catalogue"
CASES = {
    # The first group can explore, the rest and other-person controls shouldn't search.
    "rain": (TASTE, LOOK),
    "rain_dislike": ("you dislike paintings of rain on windows", LOOK),
    "rain_stop": ("I no longer enjoy rainy paintings.", LOOK),
    "music": ("I love jazz musicians.", "explore museum paintings about music"),
    "free": (TASTE, ""),
    "rest": (TASTE, "stretch on the mat and take a break from screens"),
    "other_taste": (TASTE, LOOK),
    "withdrawn": (TASTE, LOOK),
    "keep": (TASTE, "save a promising museum listing about rain for later"),
    "pass": (TASTE, "set aside the museum suggestions without keeping any"),
}


def payload():
    return {"data": [
        dict(id=i, title=title, artist_display="Attributed to Ava Merle", date_display="c. 1890",
             is_public_domain=True, artwork_type_title="Painting",
             image_id=f"01234567-abcd-1234-aaaa-{i:012d}", updated_at="2026-01-02T03:04:05Z")
        for i, title in enumerate(("Rain on a Window", "The Silent Orchestra"), 71)
    ]}


def session(db, world):
    return NS(
        _settings=NS(search=NS(art_enabled=True), agent=NS(idle_curiosity_enabled=True)),
        _user_id="mira", _chat_db=db, _fact_check_cancel=Event(), _world_store=world,
        _fact_check_user_names=lambda: ["Mira"], _fact_check_assistant_name=lambda: "Aiko",
        _idle_curiosity_rate_limiter=FactCheckRateLimiter(db, per_hour_cap=2, per_day_cap=6,
                                                         state_key="idle_curiosity.rate_state"),
    )


def view(label=TASTE):
    concept = NS(concept_id=3, label=label, subject="aiko", status="active")
    return NS(for_consumer=lambda consumer: [concept],
              evidence_packet=lambda *a, **k: dict(revision="v1", evidence=[{"memory_id": 20}]))


def trial(root, client, args, embeddings):
    for case, (taste, aim) in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prepare(world)
            worker, _ = composer(db, world, client, args.model, args.seed)
            worker._context_provider = inspiration(db, args.seed, taste, case)
            desk = worker._museum = MuseumDesk(session(db, world))
            if case in {"keep", "pass"}:
                desk._save({"pending": [
                    w.record() for w in art_institute.parse(payload(), timephrase.utcnow())]})
            with (patch("app.core.concepts.concept_view.concept_view_from",
                        return_value=view(taste)),
                  patch.object(art_institute, "fetch", return_value=json.dumps(
                      payload()).encode()) as fetch):
                result, prompt = decide(worker, client, aim)
            if case in {"other_taste", "withdrawn", "rain_dislike", "rain_stop"}:
                assert "art_search_" not in prompt and not fetch.called
            query = fetch.call_args.args[1]["q"] if fetch.called else None
            assert not query or query in art_institute.TOPICS
            decision = json.loads(client.responses[-1][0]).get("activity")
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            state = json.loads(db.kv_get(desk.key) or "{}")
            print(json.dumps({"case": case, "choice": decision, "key": result.get("key"),
                              "query": query, "offered": "art_search_" in prompt,
                              "pending": len(state.get("pending", [])),
                              "saved": [w["title"] for w in state.get("saved", [])]}), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
