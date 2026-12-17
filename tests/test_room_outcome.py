import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.core.conversation.room_outcome import RoomChoices, ground_room_reply
from app.core.infra import timephrase


def test_only_completed_changes_count_for_the_current_session():
    choices = RoomChoices()
    choices.enter("one")
    choices.start_pass()
    choices.observe(SimpleNamespace(ok=True, name="consume_item", content=json.dumps(
        {"ok": True, "ate": 2, "name": "pear", "remaining": 900})))
    choices.observe(SimpleNamespace(ok=True, name="consume_item", content=json.dumps(
        {"ok": True, "ate": 1, "name": "pear"})))
    assert choices.only_changes
    choices.observe(SimpleNamespace(ok=True, name="consume_item", content='{"ok":true}'))
    assert not choices.only_changes
    choices.start_pass()
    assert not choices.only_changes
    for name, body in (("consume_item", {"ok": False}), ("inspect_item", {"ok": True}),
                       ("water_plant", {"ok": True, "already_applied": True}),
                       ("leave_keepsake_note", {"saved": False})):
        choices.observe(SimpleNamespace(ok=True, name=name, content=json.dumps(body)))
    assert not choices.only_changes
    hint = choices.guidance(["move_to"])
    assert '"consume_item pear": 3' in hint and "900" not in hint
    assert "water_plant" not in hint and "inspect_item" not in hint
    assert not choices.guidance(["inspect_item", "get_time"])
    choices.enter("two")
    assert "pear" not in choices.guidance(["move_to"])


def test_count_check_prefers_inspection_and_keeps_last_count_out_of_unrelated_turns():
    choices = RoomChoices()
    choices.enter("one")
    choices.observe(SimpleNamespace(ok=True, name="consume_item", content=json.dumps(
        {"ok": True, "ate": 2, "name": "pear", "remaining": 7})))
    question = "How many pears are left?"
    tools = ["consume_item", "inspect_item"]
    assert "inspect_item" in choices.guidance(tools, question=question)
    assert "respond_directly" in choices.guidance(["consume_item"], question=question)
    assert "inspect_item" not in choices.guidance(tools, question="How much did you like it?")
    assert "inspect_item" not in choices.guidance(tools, question="How many songs did we hear?")
    assert not choices.last_count("I'm worried about all those pears.")
    assert not choices.last_count("How many spears are left?")
    assert not choices.last_count("How many tangerines are left?")
    count = choices.last_count(question)
    assert json.loads(count) == {"item": "pear", "left_after_last_use": 7}
    messages = [{"role": "user", "content": question}]
    assert ground_room_reply(messages, 1, question, tools, followup=True, last_count=count)
    assert count in messages[0]["content"] and "last count" in messages[0]["content"]
    choices.enter("two")
    assert not choices.last_count(question)


def test_no_action_followup_does_not_claim_a_new_act_or_prompt_a_repeat():
    user = {"role": "user", "content": "Please, that's enough."}
    messages = [user]
    assert ground_room_reply(messages, 1, user["content"], ["change_posture"], followup=True)
    assert messages[-1] == user
    assert "Nothing new" in messages[0]["content"]
    assert "change_posture" not in messages[0]["content"]


def test_receipts_expire_and_do_not_repeat_in_private_chat():
    choices = RoomChoices()
    now = timephrase.utcnow()
    for session, delta in (("normal", 60), ("chat:noremember", 0), ("rewound", -2)):
        with timephrase.scoped_now(lambda: now):
            choices.enter(session)
            choices.start_pass()
            choices.observe(SimpleNamespace(name="change_posture", ok=True,
                                            content='{"state":{"posture":"standing"}}'))
        with timephrase.scoped_now(lambda d=delta: now + timedelta(minutes=d)):
            choices.enter(session)
            assert not choices.only_changes
            assert "change_posture" not in choices.guidance(["move_to"])


def result(name, payload):
    return {"role": "tool", "name": name, "tool_call_id": "call-id", "content": json.dumps(payload)}


@pytest.mark.parametrize("request_text", [
    "Please find the lemon thyme and water it now.",
    "Would you move to the desk if you want to?",
    "You could pick up that book.",
    "Open the parcel if you feel like it.",
    "Could you leave a note in the box?",
])
def test_direct_answer_keeps_previous_success_out_of_current_turn(request_text):
    history = [{"role": "system", "content": "persona"},
               result("water_plant", {"ok": True, "name": "Mint"})]
    user = {"role": "user", "content": request_text}
    messages = [*history, user]
    assert ground_room_reply(messages, len(messages), request_text, ["perform_home_action"])
    assert messages[:-2] == history and messages[-1] == user
    assert messages[-2]["role"] == "system"
    assert "No room action" in messages[-2]["content"]
    assert "still where you started" in messages[-2]["content"]


@pytest.mark.parametrize("text", [
    "I water the mint when the soil feels dry.",
    "What do you think about the bookshelf?",
    "Did you water the mint?",
    "I want to drink some water.",
    "The parcel is open already.",
    "Please open the report.",
    "Water is good for the mint.",
])
def test_an_observation_or_status_question_is_not_a_new_request(text):
    messages = [{"role": "user", "content": text}, result("inspect_item", {"ok": True})]
    assert not ground_room_reply(messages, 1, text, ["water_plant", "inspect_item"])
    assert len(messages) == 2 and "reply_guidance" not in messages[1]["content"]


@pytest.mark.parametrize(("name", "payload", "expected"), [
    ("inspect_item", {"ok": True, "name": "Mug"}, "No room action"),
    ("available_home_actions", {"actions": ["start_bath"]}, "No room action"),
    ("drawing_loans", {"items": []}, "No room action"),
    ("drawing_loans", {"already_applied": False, "holder": "aiko"}, "confirmed: drawing_loans"),
    ("consume_item", {"ok": False, "note": "Inedible"}, "did not get confirmation"),
    ("water_plant", {"ok": False, "error": "Moved but failed"}, "partial progress"),
    ("leave_keepsake_note", {"saved": False, "status": "review"}, "existing:"),
    ("leave_keepsake_note", {"saved": True, "status": "revised"}, "confirmed:"),
    ("perform_home_action", {"already_applied": True}, "existing:"),
    ("perform_home_action", {"mode": "simulated_home_action", "action": "start_bath"},
     "confirmed: perform_home_action"),
    ("move_to", {"state": {"location_id": 8}}, "confirmed: move_to"),
    ("take_item", {"holding": "toy"}, "did not get confirmation"),
])
def test_guidance_preserves_result_data_and_distinguishes_existing_steps(name, payload, expected):
    original = result(name, payload)
    messages = [original]
    assert ground_room_reply(messages, 0, "Could you pick up the mug?", ["take_item"])
    assert original == result(name, payload)
    assert messages[0]["tool_call_id"] == original["tool_call_id"]
    body = json.loads(messages[0]["content"])
    assert expected in body.pop("reply_guidance")
    assert body == payload


@pytest.mark.parametrize(("name", "payload", "quantity"), [
    ("consume_item", {"ok": True, "ate": 2, "remaining": 7}, 7),
    ("consume_item", {"ok": True, "ate": 1, "remaining": 0}, 0),
    ("inspect_item", {"quantity": 17}, 17),
    ("consume_item", {"ok": False, "remaining": 21}, None),
    ("consume_item", {"ok": True, "already_applied": True, "remaining": 21}, None),
    ("inspect_item", {"error": "missing", "quantity": 21}, None),
    ("inspect_item", {"quantity": True}, None),
    ("inspect_item", {"quantity": -1}, None),
    ("inspect_item", {"quantity": "unknown"}, None),
    ("put_item", {"ok": True, "quantity": 2}, None),
])
def test_stock_uses_only_observed_or_final_quantity(name, payload, quantity):
    original = result(name, payload)
    messages = [original]
    ground_room_reply(messages, 0, "How much is left?", [name])
    data = json.loads(messages[-1]["content"])
    note = data.pop("reply_guidance", "")
    assert payload == data and original == result(name, payload)
    if quantity is None:
        assert "current count" not in note
    else:
        assert f"current count is exactly {quantity}." in note
        assert "already been deducted" in note
        assert "skip the tally" in note


def test_second_room_action_leaves_the_count_with_its_source():
    first = result("consume_item", {"ok": True, "ate": 1, "remaining": 19})
    seat = result("change_posture", {"state": {"posture": "sitting"}})
    messages = [first, seat]
    assert ground_room_reply(messages, 0, "Sit down", ["consume_item", "change_posture"])
    assert "exactly 19" in messages[0]["content"]
    assert "19" not in messages[1]["content"]
    assert "reply_guidance" not in first["content"]


def test_a_fresh_read_supersedes_a_previous_count_without_inventing_an_action():
    user = {"role": "user", "content": "What's the count?"}
    check = result("inspect_item", {"name": "pear", "quantity": 3, "item_id": 7})
    messages = [user, check]
    assert ground_room_reply(messages, 1, user["content"], ["inspect_item"],
                             followup=True, last_count='{"left_after_last_use": 4}')
    assert messages[0] == user
    hint = json.loads(messages[-1]["content"])["reply_guidance"]
    assert "exactly 3" in hint and "4" not in hint and "confirmed:" not in hint


def test_partial_results_keep_independent_steps_and_other_tools_separate():
    move = result("move_to", {"state": {"location_id": 9}})
    failed = result("water_plant", {"ok": False, "error": "out of reach"})
    lookup = result("get_time", {"time": "12:00"})
    messages = [move, failed, lookup]
    assert ground_room_reply(messages, 0, "How are you?", [])
    guidance = json.loads(messages[1]["content"])["reply_guidance"]
    assert "confirmed: move_to" in guidance and "unconfirmed: water_plant" in guidance
    assert messages[0] == move and messages[2] == lookup
    assert "out of reach" not in guidance


def test_unrelated_tool_and_missing_world_registry_leave_the_reply_alone():
    messages = [{"role": "user", "content": "Please open the report."},
                result("read_file", {"ok": True})]
    assert not ground_room_reply(messages, 1, messages[0]["content"], ["read_file"])


def test_retry_may_recover_and_repeated_failures_remain_unconfirmed():
    failed = result("water_plant", {"ok": False})
    failures = [failed, failed]
    assert ground_room_reply(failures, 0, "Please water it.", ["water_plant"])
    note = json.loads(failures[-1]["content"])["reply_guidance"]
    assert "did not get confirmation" in note and "haven't tried again" not in note
    recovered = [failed, result("water_plant", {"ok": True, "name": "Mint"})]
    assert ground_room_reply(recovered, 0, "Please water it.", ["water_plant"])
    note = json.loads(recovered[-1]["content"])["reply_guidance"]
    assert "unconfirmed: water_plant. confirmed: water_plant" in note


@pytest.mark.parametrize(("when", "inspection", "supported"), [
    ("before", {"name": "Mint", "item_id": 5}, False),
    ("after", {"name": "Mint", "item_id": 5}, True),
    ("after", {"name": "Mint", "item_id": 6}, False),
    ("after", {"name": "Thyme", "item_id": 6}, False),
    ("after", {"ok": False, "name": "Mint", "item_id": 5}, False),
])
def test_effect_requires_a_later_observation_of_the_same_target(when, inspection, supported):
    user = {"role": "user", "content": "Can you check the leaves?"}
    action = result("water_plant", {"ok": True, "name": "Mint", "item_id": 5})
    check = result("inspect_item", inspection)
    messages = [user, action, check] if when == "after" else [user, check, action]
    assert ground_room_reply(messages, 1, user["content"], ["water_plant", "inspect_item"])
    assert messages[1] == user and "imagined" in messages[0]["content"]
    hint = json.loads(messages[-1]["content"])["reply_guidance"]
    assert ("later check" in hint) == supported
    assert ("No follow-up observation" in hint) != supported


def test_later_observation_stays_with_its_item_and_does_not_transfer_to_next_action():
    action = result("put_item", {"ok": True, "item_id": 5})
    check = result("inspect_item", {"item_id": 5, "name": "Book"})
    other = result("inspect_item", {"item_id": 6, "name": "Book"})
    messages = [action, check, other]
    assert ground_room_reply(messages, 0, "", [])
    assert "later check" in messages[1]["content"] and messages[2] == other
    messages = [action, check, result("take_item", {"ok": True, "item_id": 6})]
    assert ground_room_reply(messages, 0, "", [])
    assert "No follow-up observation" in messages[-1]["content"]


def test_remodel_question_read_does_not_turn_inventory_into_changes():
    check = result("look_around", {"home_changes": "Library renovated", "here": {
        "name": "desk", "items": ["mug"]}})
    messages = [check]
    assert ground_room_reply(messages, 0, "I rebuilt your apartment.", ["look_around"])
    assert "Library renovated" in messages[-1]["content"]
    assert "mug" not in messages[-1]["content"] and "mug" in check["content"]
