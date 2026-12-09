import json

import pytest

from app.core.conversation.room_outcome import ground_room_reply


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
