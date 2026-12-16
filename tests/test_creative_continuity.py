"""Source-bound creative interests through the idle planner, executor and journal."""
from contextlib import closing
from datetime import timedelta
import json
from unittest.mock import Mock, patch

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world import idle_continuity as ideas
from app.core.world import in_progress_beat
from app.core.world.idle_activity_worker import IdleAwayActivityWorker, load_journal
from app.core.world.idle_creations import MAX_REVISIONS, prompt_context
from app.core.world.idle_life_store import IdleLifeStore
from app.core.world.idle_life_trace import trace_run
from app.core.world.world_store import WorldStore
from scripts.creative_continuity_replay import compose, composer, setup, source_plan


@pytest.fixture
def room(tmp_path):
    path = tmp_path / "creative.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        setup(world)
        yield db, world, Mock(), Mock(model="test", seed=71)


@pytest.mark.parametrize("medium,phrase,other", [
    ("writing", "paper fox", "new_sketch"), ("art", "kite with two tails", "writing"),
    ("pause", "a long pause", "new_sketch"), ("repeat", "two short beats", "new_sketch"),
])
def test_actual_work_can_inspire_another_medium_without_becoming_a_preference(
    room, medium, phrase, other,
):
    db, world, client, args = room
    now = timephrase.utcnow()
    plan, receipt, _ = compose(*room, fixture=source_plan(world, medium, "keep"))
    entry = load_journal(db.kv_get)[-1]
    assert entry["next_interest"]["source"] == receipt["item_id"]
    assert phrase not in json.dumps(entry["next_interest"])
    assert "free_choice" not in entry
    assert plan.next_interest["field"] == ("note" if medium == "art" else "text")
    items = world.list_items()

    def hint(rows, options=(other,)):
        return ideas.inspiration(rows, items, now + timedelta(hours=2), options)

    assert phrase in hint([entry])
    assert not hint([entry], ["reading", "hang_print"])
    assert not hint([dict(entry, interrupted=True)])
    assert not ideas.inspiration([entry], [], now + timedelta(hours=2), [other])
    assert not ideas.inspiration([entry], items, now + timedelta(days=8), [other])
    assert not hint([entry, dict(entry, activity=other, next_interest=None)])
    paused = dict(at=entry["at"], activity="stretching")
    assert phrase in hint([entry, paused])
    assert not hint([entry] + [paused] * 8)
    for change in ({"digest": "bad"}, {"start": -1}, {"size": 0}, {"saved_at": "bad"}):
        broken = dict(entry, next_interest={**entry["next_interest"], **change})
        assert not hint([entry, broken])
    with timephrase.scoped_now(lambda: now + timedelta(hours=1)):
        _, _, prompt = compose(*room, fixture={
            "activity": "stretching", "location_slug": "desk", "next_interest": "release",
        })
    assert "you picked out" in prompt
    assert not hint(load_journal(db.kv_get))
    assert world.get_item(receipt["item_id"])


@pytest.mark.parametrize("medium", ["writing", "art"])
def test_a_changed_or_replaced_revision_cannot_retain_an_old_focus(room, medium):
    db, world, _, _ = room
    _, receipt, _ = compose(*room, fixture=source_plan(world, medium, "keep"))
    entry = load_journal(db.kv_get)[-1]
    item = world.get_item(receipt["item_id"])
    if medium == "writing":
        rows = item.state["revisions"]
        rows[-1]["text"] += " More."
    else:
        rows = item.state["home_sketchbook"]["pages"][-1]["revisions"]
        rows[-1]["strokes"][0]["points"][0][0] += 1
    assert not ideas.inspiration([entry], [item], timephrase.utcnow(), ["writing"])
    item = world.get_item(receipt["item_id"])
    if medium == "writing":
        rows = item.state["revisions"]
    else:
        rows = item.state["home_sketchbook"]["pages"][-1]["revisions"]
    rows.append(dict(rows[-1], revision=2, at="2026-01-01T00:00:00+00:00"))
    assert not ideas.inspiration([entry], [item], timephrase.utcnow(), ["writing"])


@pytest.mark.parametrize("bad", [None, ["paper fox"], "fox in snow", "a", "a" * 81, "the\nfox"])
def test_invalid_idea_does_not_cancel_valid_writing_or_invent_a_return(bad):
    assert not ideas.creative_interest({"return_to": bad}, "", text="A paper fox.")
    assert ideas.creative_interest({"return_to": bad}, "reading", text="A paper fox.") == "reading"


def test_release_wins_and_failed_or_retried_saves_cannot_create_an_idea():
    blob = {"return_to": "waves"}
    assert ideas.creative_interest(blob, "release", title="Blue waves") == "release"
    focus = ideas.creative_interest(blob, "writing", title="Blue waves")
    assert focus["direction"] == "writing"
    receipt = {"item_id": 1, "drawing_sha256": "abc"}
    for effects in ([], [dict(receipt, already_applied=True)], [receipt, receipt], [{}]):
        entry = {}
        ideas.record(entry, focus, effects, None)
        assert not entry


@pytest.mark.parametrize("verb", ["hang_print", "offer_gift", "sign_print"])
def test_a_copy_can_prompt_a_return_only_to_its_original_page(room, verb):
    db, world, _, _ = room
    now = timephrase.utcnow()
    with timephrase.scoped_now(lambda: now - timedelta(hours=4)):
        _, saved, _ = compose(*room, fixture=source_plan(world, "art", "omit"))
        if verb == "sign_print":
            token = next(r["token"] for r in world.available_home_actions()["actions"]
                         if r["action"] == "hang_print")
            world.perform_home_action(token, autonomous=True)
    action = next(r for r in world.available_home_actions()["actions"] if r["action"] == verb)
    blob = {"home_action_token": action["token"], "return_to": "kite with two tails"}
    plan, receipt, _ = compose(*room, fixture=blob)
    entry = load_journal(db.kv_get)[-1]
    assert entry["next_interest"]["source"] == saved["item_id"]
    assert entry["next_interest"]["revision"] == 1
    assert "kite with two tails" in ideas.inspiration([entry], world.list_items(),
                                                      timephrase.utcnow(), ["writing"])
    item = world.get_item(saved["item_id"])
    item.state["home_sketchbook"]["pages"][0]["id"] = "some other page"
    assert not ideas.inspiration([entry], [item], timephrase.utcnow(), ["writing"])
    other = {**receipt}
    key = "gift" if verb == "offer_gift" else "print"
    other[key] = dict(receipt[key], page_id="different")
    rejected = {}
    ideas.record(rejected, plan.next_interest, [other], None)
    assert not rejected


def test_saved_text_gives_an_unambiguous_revision_only_when_editable(room):
    _, world, _, _ = room
    _, receipt, _ = compose(*room, fixture=source_plan(world, "scene", "keep"))
    item = world.get_item(receipt["item_id"])
    prompt = prompt_context([item])
    assert f"item_id={item.id}, base_revision=1;" in prompt
    assert "base_revision" not in prompt_context([item], can_write=False)
    rows = item.state["revisions"]
    for number in range(2, MAX_REVISIONS + 1):
        rows.append(dict(rows[0], revision=number))
    full = prompt_context([item])
    assert "Read only" in full and "glass key" in full and "base_revision" not in full


def test_model_can_choose_a_new_direction_without_confirming_a_preference(room):
    db, world, client, args = room
    now = timephrase.utcnow()
    with timephrase.scoped_now(lambda: now - timedelta(hours=2)):
        compose(*room, fixture=source_plan(world, "writing", "keep"))
    worker = IdleAwayActivityWorker(
        world_store=world, kv_get=db.kv_get, kv_set=db.kv_set, ollama=client,
        model=args.model, user_display_name_provider=lambda: "Mira", cooldown_seconds=0,
        llm_activity_ratio=1, in_progress_ratio=0, episode_ratio=0,
    )
    art = source_plan(world, "art", "keep")
    art["choice_reason"] = "own_interest"
    client.chat_json.return_value = json.dumps(art), {}
    store = IdleLifeStore(db)
    with trace_run(store, "away_activity", world=world), patch.object(
        worker, "_today_intention", return_value=None,
    ):
        result = worker.run()
    assert result["key"] == "home_new_sketch"
    prompt = client.chat_json.call_args.args[0][-1]["content"]
    assert 'you picked out "paper fox"' in prompt and "low flat roof" not in prompt
    event = store.history(kind="model_options")["events"][0]["payload"]
    assert event["choice_inputs"]["optional_inspiration"]
    rows = load_journal(db.kv_get)
    assert "free_choice" not in rows[-1]
    hint = ideas.inspiration(rows, world.list_items(), timephrase.utcnow(), ["writing"])
    assert "kite with two tails" in hint and "paper fox" not in hint


@pytest.mark.parametrize("bottom", [320, 380, 512])
def test_only_new_drafts_fit_the_page_and_keep_all_their_strokes(room, bottom):
    from app.core.world.home_sketches import inspect_sketch, validate_drawing

    _, world, _, _ = room
    proposal = source_plan(world, "art", "keep")
    art = proposal["drawing"]
    art["strokes"] = [{"points": [[50, 40], [250, 40], [50, bottom], [250, bottom]]},
                      {"points": [[125, 80], [125, 300]], "width": 6}]
    if bottom > 320:
        with pytest.raises(ValueError):
            world.perform_home_action(proposal["home_action_token"], drawing=art)
    plan, receipt, _ = compose(*room, fixture=proposal)
    saved = inspect_sketch(world.get_item(receipt["item_id"]))["drawing"]
    assert validate_drawing(plan.home_action_drawing) == plan.home_action_drawing
    assert saved["strokes"] == plan.home_action_drawing["strokes"]
    assert saved["note"] == art["note"] and saved["strokes"][1]["width"] == 6
    scale = 320 / bottom
    for before, after in zip(art["strokes"], saved["strokes"], strict=True):
        for (x, y), point in zip(before["points"], after["points"], strict=True):
            assert point == pytest.approx([256 + (x - 256) * scale, y * scale])
    if bottom > 320:
        revise = next(a for a in world.available_home_actions()["actions"]
                      if a["action"] == "revise_sketch")
        proposal["home_action_token"] = revise["token"]
        assert compose(*room, fixture=proposal)[0] is None
        assert len(world.home_action_receipts()) == 1


def test_large_visible_page_has_bounded_space_for_one_complete_reply():
    from app.core.world.idle_activity_composition_mixin import _drawing_budget

    def entry(count):
        strokes = [{"points": [[130.5432, 255.1234]] * 8}] * count
        return {"sketch_context": {"latest_drawing": {"strokes": strokes}}}

    assert _drawing_budget([{}, entry(1)]) == 1200
    budget = _drawing_budget([entry(7)])
    assert 1200 < budget < 2048
    assert _drawing_budget([entry(7), entry(7)]) == budget
    assert _drawing_budget([entry(24)]) == 2048


def test_wide_drafts_keep_their_proportions_and_vertical_margins():
    from app.core.world.home_sketches import fit_new_sketch_draft

    art = {"title": "Lantern", "strokes": [{"points": [[0, 0], [520, 320]]}]}
    first, last = fit_new_sketch_draft(art)["strokes"][0]["points"]
    assert first[0] == 0 and last[0] == 512
    assert last[1] - first[1] == pytest.approx(320 * 512 / 520)
    assert first[1] == pytest.approx(320 - last[1])


@pytest.mark.parametrize("point", [[0, 641], [1025, 400], [-1, 420], [False, 380], [1, -2],
                                   [1, float("nan")], [2, float("inf")]])
def test_broken_coordinates_never_become_a_successful_sketch(room, point):
    db, world, _, _ = room
    proposal = source_plan(world, "art", "keep")
    proposal["drawing"]["strokes"][0]["points"][0] = point
    assert compose(*room, fixture=proposal)[0] is None
    assert not world.home_action_receipts() and not load_journal(db.kv_get)


@pytest.mark.parametrize("selected", ["writing", "art", "rest"])
def test_a_mixed_plan_never_silently_discards_one_work(room, selected):
    db, world, _, _ = room
    art = source_plan(world, "art", "omit")
    text = source_plan(world, "writing", "omit")
    action = {"writing": text, "art": art, "rest": {"activity": "idle", "location_slug": "desk"}}
    mixed = dict(action[selected], drawing=art["drawing"], creation=text["creation"])
    before = world.snapshot()
    assert compose(*room, fixture=mixed)[0] is None
    assert world.snapshot() == before and not load_journal(db.kv_get)


@pytest.mark.parametrize("form,text", [
    ("riddle", "Who answers from the canyon wall with only the words you lend me?"),
    ("lyrics", "Row by moonlight, row by day, bring the little boat back this way."),
    ("game_rules", "Each turn flip a coin. Heads moves one step. First to five steps wins."),
])
def test_new_forms_are_saved_revisable_and_optional(room, form, text):
    from app.core.world.idle_creations import inspect_revision

    _, world, _, _ = room
    draft = {"form": form, "text": text, "title": "Small hours"}
    choice = {"activity": "writing", "location_slug": "desk", "creation": draft,
              "return_to": "Small hours"}
    _, receipt, prompt = compose(*room, fixture=choice)
    assert form in prompt and "home_new_sketch_" in prompt
    item_id = receipt["item_id"]
    draft.update(item_id=item_id, base_revision=1, title="Another round")
    _, revision, prompt = compose(*room, fixture=choice)
    assert 'you picked out "Small hours"' in prompt
    assert revision["revision"] == 2 and revision["item_id"] == item_id
    item = world.get_item(item_id)
    assert inspect_revision(item, 1)["text"] == text
    assert inspect_revision(item)["form"] == form
    assert inspect_revision(item)["mode"] == "creative_fiction"
    assert compose(*room, fixture=choice)[0] is None  # stale
    draft.update(base_revision=2, title="Another round again")
    assert compose(*room, fixture=choice)[1]["revision"] == 3
    draft.update(base_revision=3, title="Fourth round")
    plan, _, prompt = compose(*room, fixture=choice)
    assert plan is None and "game_rules" not in prompt.split("Choose exactly one activity")[-1]
    assert "home_new_sketch_" in prompt


@pytest.mark.parametrize("structured", [False, True])
def test_format_tracks_the_menu_without_dropping_choices_or_adding_actions(room, structured):
    import jsonschema

    from app.core.world.idle_life_simulation_model import BudgetedModel
    from app.llm.llm_gate import GatedChatClient

    db, world, client, args = room
    client.supports_open_object_schema = structured
    client.chat_json.return_value = json.dumps({"activity": "idle", "location_slug": "desk"}), {}
    proxy = BudgetedModel(GatedChatClient(client, None, 1))
    worker, snap = composer(db, world, proxy, args.model, args.seed)
    plan = worker._compose_plan_llm("Mira", snap.locations, snap.items)
    assert plan.key == "nap" and client.chat_json.call_count == 1
    kwargs = client.chat_json.call_args.kwargs
    if not structured:
        assert kwargs["format_json"] and "json_schema" not in kwargs
        return
    prompt = client.chat_json.call_args.args[0][-1]["content"]
    choices = prompt.split('{"activity": "<')[1].split('>"')[0].split("|")
    schema = kwargs["json_schema"]
    allowed = [key for branch in schema["anyOf"]
               for key in branch["properties"]["activity"]["enum"]]
    assert sorted(allowed) == sorted(choices)
    validate = jsonschema.Draft202012Validator(schema).is_valid
    art = source_plan(world, "art", "keep")["drawing"]
    action = next(key for key in choices if key.startswith("home_new_sketch_"))
    sketch = {"activity": action, "drawing": art, "next_interest": "writing"}
    text = source_plan(world, "writing", "keep")
    text["creation"].update(item_id=None, base_revision=0)
    assert validate(sketch) and validate(text)
    assert validate({"activity": "idle", "location_slug": "desk", "next_interest": "release"})
    assert not validate(dict(sketch, creation=text["creation"]))
    assert not validate(dict(text, drawing=art))
    assert not validate(dict(sketch, activity="home_new_sketch_999"))
    assert not validate(dict(text, creation=dict(text["creation"], item_id=17)))
    art["strokes"][0]["shade"] = 0.5
    assert not validate(sketch)


def test_schema_keeps_live_targets_and_requires_no_unavailable_work():
    import jsonschema

    from app.core.world.idle_plan_schema import plan_schema

    schema = plan_schema({"home_sign_print_1": {"action": "sign_print"}},
                         {"reading": ["An Island"]}, ["desk"], ["reading"], [], can_write=False)
    validate = jsonschema.Draft202012Validator(schema).is_valid
    assert validate({"activity": "home_sign_print_1"})
    assert not validate({"activity": "home_sign_print_1", "drawing": {}})
    reading = {"activity": "reading", "location_slug": "desk", "changed_item": "An Island"}
    assert validate(reading)
    assert not validate(dict(reading, changed_item="A Lake"))
    assert not validate(dict(reading, location_slug="dock"))
    assert "creation" not in json.dumps(schema) and "drawing" not in json.dumps(schema)


def test_a_delayed_writing_idea_only_becomes_available_after_completion(room):
    db, world, client, args = room
    now = timephrase.utcnow()
    worker, snap = composer(db, world, client, args.model, args.seed)
    client.chat_json.return_value = json.dumps(source_plan(world, "writing", "keep")), {}
    plan = worker._compose_plan_llm("Mira", snap.locations, snap.items)
    with (patch.object(worker, "_choose_plan", return_value=plan),
          patch.object(worker, "_today_intention", return_value=None),
          patch.object(worker, "_should_leave_open", return_value=True)):
        worker.run()
    assert not load_journal(db.kv_get)
    assert in_progress_beat.load(db.kv_get).next_interest == plan.next_interest
    with timephrase.scoped_now(lambda: now + timedelta(hours=3)):
        resumed, _ = composer(db, world, client, args.model, args.seed)
        resumed.run()
        rows = load_journal(db.kv_get)
        assert "paper fox" in ideas.inspiration(rows, world.list_items(), timephrase.utcnow(),
                                               ["new_sketch"])
