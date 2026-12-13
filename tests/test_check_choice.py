import json
from threading import Event
from types import SimpleNamespace

import pytest

from app.core.conversation.check_choice import (
    CHECK_CHOICE, CHECK_LIMIT_CONTRACT, check_contract, check_options, check_reply,
    repeat_result, repeat_trial, selected_check,
)
from app.core.conversation.comparison_report import ComparisonReport
from app.core.conversation.diagnostic_capture import changed_test_condition, diagnostic_capture
from app.core.conversation.opinion_read import read_opinion
from tests.test_opinion_read import Client

REQUEST = "How can I tell if the slow image preview is caused by the network or local rendering?"
AUDIO = "What single check would tell us if the hiss is due to the call app or my mic?"
SKETCH = "How could we tell whether the smudges are down to the paper or my pencil?"
GARDEN = "How can I tell if the brown tips are due to the pot size or the soil mix?"


@pytest.mark.parametrize(("change", "kept"), [("pot size", "soil mix"), ("soil mix", "pot size")])
def test_past_comparisons_bind_the_generated_control_and_both_predictions(change, kept):
    proposal = {"change": change, "match": "light level"}
    contract = check_contract(GARDEN)
    assert len(contract) + 2 <= len(CHECK_CHOICE)
    client = Client(proposal, "stop")
    messages = [{"role": "system", "content": CHECK_CHOICE},
                {"role": "user", "content": GARDEN}]
    spoken = read_opinion(client, messages, CHECK_CHOICE, model="fixture", options={},
                          stop_event=Event())
    assert client.messages[-1]["content"].endswith(contract)
    option = selected_check(GARDEN, spoken)
    assert option.yes == "the " + kept and option.no == "the " + change
    assert "light level" in option.question
    assert not selected_check(GARDEN, spoken.replace("disappeared", "persisted"))
    assert not selected_check(GARDEN.replace("pot size", "container"), spoken)
    assert not selected_check(GARDEN[:-1] + ", no more tests?", spoken)
    rows = [SimpleNamespace(role="user", id=3, content=GARDEN),
            SimpleNamespace(role="assistant", id=4, content=spoken)]
    capture = diagnostic_capture(rows, None)
    assert capture.notes["next_check"]["evidence_message_ids"] == [4]
    assert not capture.notes["causal_check"]["result_applies"]
    prefix = f"Similar light level, same {kept}, different {change}. "
    assert repeat_result(option.question, prefix + "The brown tips persisted.") == 0
    assert repeat_result(option.question, prefix + "The brown tips disappeared.") == 1
    for changed in ("The light level changed too.", f"I also changed the {kept}.",
                    "I used a different light level.", "The light level was different."):
        assert changed_test_condition(option.question, changed)
        assert repeat_result(option.question, changed + " The brown tips disappeared.") is None


@pytest.mark.parametrize("proposal", [
    {"change": "pot size", "match": "soil mix"},
    {"change": "pot size", "match": "brown tips"},
    {"change": "pot size", "match": "change the fertilizer"},
    {"change": "pot size", "match": "light level", "yes": "pot size"},
    {"change": "pot size", "match": "light level", "skip": True},
    {"change": "soil mix", "match": "light level"},
    {"change": "pot size", "match": ["light"]}, {"skip": True}, {},
])
def test_inconclusive_or_disallowed_past_proposals_leave_no_comparison(proposal):
    text = GARDEN[:-1] + ", without changing the soil mix?"
    spoken = check_reply(proposal, text)
    assert spoken and "fits better" not in spoken and not selected_check(text, spoken)


@pytest.mark.parametrize("limit", ["from one batch alone", "with no further tests"])
def test_past_evidence_limits_do_not_trigger_a_check(limit):
    text = GARDEN[:-1] + " " + limit + "?"
    messages = [{"role": "system", "content": CHECK_CHOICE}, {"role": "user", "content": text}]
    spoken = read_opinion(None, messages, CHECK_CHOICE, model="unused", options={},
                          stop_event=Event())
    assert "leave both open" in spoken and not selected_check(text, spoken)


def test_overlapping_factor_names_ask_for_distinction_before_any_comparison():
    text = "How can I tell if the smears are due to the drying time or the time it dried?"
    messages = [{"role": "system", "content": CHECK_CHOICE}, {"role": "user", "content": text}]
    spoken = read_opinion(None, messages, CHECK_CHOICE, model="unused", options={},
                          stop_event=Event())
    assert "what sets them apart" in spoken.lower() and not selected_check(text, spoken)


@pytest.mark.parametrize(("left", "right"), [
    ("shelf depth", "box depth"), ("front caster", "rear caster"),
    ("table length", "table width"), ("morning bus route", "evening bus route"),
])
def test_parallel_factor_names_allow_a_choice_instead_of_forcing_clarification(left, right):
    text = f"How can I tell if the gap is due to the {left} or the {right}?"
    trial = repeat_trial(text)
    assert not trial.overlapping
    for changed, kept in ((left, right), (right, left)):
        spoken = check_reply({"change": changed, "match": "alignment"}, text)
        option = selected_check(text, spoken)
        assert (option.yes, option.no) == ("the " + kept, "the " + changed)
    assert not selected_check(text, check_reply({"skip": True}, text))


@pytest.mark.parametrize("names", ["route or the bus route", "position or the seating position",
                                   "departure time or the time we left"])
def test_containment_and_rephrasing_cannot_bind_a_comparison(names):
    text = f"How can I tell if the delays are due to the {names}?"
    trial = repeat_trial(text)
    assert trial.overlapping
    assert not trial.past_option(trial.items[0], "weather")


@pytest.mark.parametrize("text", [
    "How can I tell whether I prefer the blue poster or the yellow one?",
    "How can I tell if my headache is caused by stress or dehydration?",
    "The browser lags. Should I close it or wait?",
    "Why is my printer slow?",
    "How can I tell if the printer failed?",
    "How can I tell if my slow preview is due to the network or local rendering or cache?",
    "How can I tell if my slow preview is due to the network or a low battery?",
    "How can I tell if the slow image preview is caused by the network or local rendering? "
    "Please write a report.",
])
def test_unrelated_or_open_ended_question_stays_in_chat(text):
    assert not check_options(text)
    assert not repeat_trial(text)


@pytest.mark.parametrize(("change", "kept"), [("paper", "pencil"), ("pencil", "paper")])
def test_generated_sample_carries_both_predictions_in_the_order_of_the_test(change, kept):
    task = "shade a small square"
    assert len(check_contract(SKETCH)) + 2 <= len(CHECK_CHOICE)
    reply = check_reply({"change": change, "task": task}, SKETCH)
    option = selected_check(SKETCH, reply)
    assert task in option.question
    assert option.yes == "the " + kept and option.no == "the " + change
    assert not selected_check(SKETCH, reply.replace("If yes", "If no"))
    assert not selected_check(SKETCH.replace("paper", "cardstock"), reply)
    rows = [SimpleNamespace(role="user", id=7, content=SKETCH),
            SimpleNamespace(role="assistant", id=8, content=reply)]
    capture = diagnostic_capture(rows, None)
    raw = json.dumps({"operation": "replace", "diagnostic_verdict": option.no,
                      "evidence_message_ids": [7, 8]})
    notes = json.loads(capture.bind(raw))["working_set"]
    assert notes["causal_check"]["expects_yes"] == 0
    assert notes["causal_check"]["assumptions"] == list(option.predictions)
    assert notes["next_check"]["evidence_message_ids"] == [8]
    assert "check_result" not in notes


@pytest.mark.parametrize("data", [
    {"change": "pencil", "task": "draw with another pencil"},
    {"change": "paper", "task": "shade a square and change pencils"},
    {"change": "paper", "task": "draw if the smudges disappear"},
    {"change": "paper", "task": "draw a line", "yes": "paper"},
    {"change": "ink", "task": "draw a line"}, {"skip": True}, {"reply": "If yes, paper."},
])
def test_rejected_sample_never_invites_a_second_free_form_prediction(data):
    reply = check_reply(data, SKETCH)
    assert reply and "fits better" not in reply and not selected_check(SKETCH, reply)


def test_truncated_sample_leaves_the_cause_open():
    messages = [{"role": "system", "content": CHECK_CHOICE},
                {"role": "user", "content": SKETCH}]
    reply = read_opinion(Client({"change": "paper", "task": "draw a line"}, "length"),
                         messages, CHECK_CHOICE, model="fixture", options={}, stop_event=Event())
    assert reply and not selected_check(SKETCH, reply)


def test_fixed_input_and_changed_setup():
    text = ("How can I tell if the gaps are due to the ink pad or stamp, "
            "without changing my ink pad?")
    trial = repeat_trial(text)
    assert trial.replaceable == ("stamp",)
    assert repeat_trial(text.replace(",", "")) == trial
    assert not trial.option("ink pad", "stamp a circle")
    option = trial.option("stamp", "stamp a circle")
    assert selected_check(text, option.reply()) == option
    assert not changed_test_condition(option.question, "I changed only the stamp.")
    assert not changed_test_condition(option.question, "I used a different ink color.")
    for report in ("I changed both.", "I replaced the ink pad too.", "I kept the same stamp.",
                   "I used a different ink pad. The gaps are gone."):
        assert changed_test_condition(option.question, report)
    limit = SKETCH[:-1] + ", with no further tests?"
    assert check_contract(limit) == CHECK_LIMIT_CONTRACT
    assert not selected_check(limit, check_reply({"change": "paper", "task": "draw a line"},
                                                SKETCH))


@pytest.mark.parametrize(("report", "index"), [
    ("Same paper, new pencil. The smudges remain.", 0),
    ("I swapped just the pencil. I still see the smudges.", 0),
    ("With a different pencil, the smudges disappeared.", 1),
    ("We changed the pencil and kept the same paper. The smudges are gone.", 1),
    ("The smudges are gone.", None),
    ("If I changed the pencil, the smudges disappeared.", None),
    ("I replaced the pencil. The smudges are gone, I think.", None),
    ("New paper, new pencil. The smudges are gone.", None),
    ("I changed the paper. The smudges persist.", None),
    ("I changed the pencil. The dots are gone.", None),
])
def test_only_a_complete_matching_observation_can_bypass_interpretation(report, index):
    option = repeat_trial(SKETCH).option("pencil", "shade a square")
    assert repeat_result(option.question, report) == index
    if index is None:
        return
    comparison = ComparisonReport(option.question, option.predictions, (option.yes, option.no),
                                  report, "2026-01-01")
    reply = comparison.assess(None, model="unused", context_window=1024, stop_event=Event())
    assert comparison.causes[index] + " fits better" in reply
    rows = [SimpleNamespace(role="user", id=7, content=SKETCH),
            SimpleNamespace(role="assistant", id=8, content=option.reply())]
    capture = diagnostic_capture(rows, None)
    capture.report = {"text": report, "evidence_message_ids": [9]}
    wrong = comparison.causes[1 - index]
    raw = json.dumps({"operation": "keep", "diagnostic_verdict": wrong,
                      "evidence_message_ids": [7, 8, 9]})
    notes = json.loads(capture.bind(raw))["working_set"]
    assert notes["decision_check"]["answer"] == ("yes", "no")[index]


@pytest.mark.parametrize(("request_text", "key", "yes", "no"), [
    (REQUEST, "offline", "local rendering", "a network delay"),
    (REQUEST, "transfer", "a network delay", "local rendering"),
    (AUDIO, "local", "the microphone input", "the call app"),
    (AUDIO, "swap", "the call app", "the microphone input"),
])
def test_prediction_belongs_to_aiko_and_is_not_an_observation(request_text, key, yes, no):
    option = check_options(request_text)[key]
    contract = check_contract(request_text)
    assert len(CHECK_CHOICE) >= 2 + len(contract)
    client = Client({"check": key}, "stop")
    messages = [{"role": "system", "content": CHECK_CHOICE},
                {"role": "user", "content": request_text}]
    reply = read_opinion(client, messages, CHECK_CHOICE, model="fixture", options={},
                         stop_event=Event())
    assert client.messages[-1]["content"].endswith(contract)
    assert reply == f"{option.question} If yes, {yes} fits better. If no, {no} fits better."
    rows = [SimpleNamespace(role="user", id=7, content=request_text),
            SimpleNamespace(role="assistant", id=8, content=reply)]
    capture = diagnostic_capture(rows, None)
    observation = capture.bind(json.dumps({"operation": "replace", "summary": "Comparison.",
                                          "diagnostic_verdict": no,
                                          "evidence_message_ids": [7, 8]}))
    notes = json.loads(observation)["working_set"]
    assert notes["question"]["evidence_message_ids"] == [7]
    assert notes["next_check"] == {"text": option.question, "evidence_message_ids": [8]}
    assert [h["text"].lower() for h in notes["hypotheses"]] == [yes, no]
    assert notes["causal_check"]["expects_yes"] == 0
    assert not notes["causal_check"]["result_applies"] and "check_result" not in notes


@pytest.mark.parametrize("change", [
    {"check": "local"}, {"check": "unknown"}, {"check": []}, {"check": None},
    {"reply": "[[remember:it worked]]"}, {"reply": "Would you try another test?"},
])
def test_invalid_proposal_cannot_become_a_check(change):
    assert not check_reply(change, REQUEST)


def test_no_further_test_requested():
    limit = REQUEST[:-1] + " without further testing?"
    assert not check_reply({"check": "offline"}, limit)
    explanation = "Either could explain the delay."
    client = Client({"reply": explanation}, "stop")
    messages = [{"role": "system", "content": CHECK_CHOICE},
                {"role": "user", "content": limit}]
    assert read_opinion(client, messages, CHECK_CHOICE, model="fixture", options={},
                        stop_event=Event()) == explanation
    assert client.messages[-1]["content"].endswith(CHECK_LIMIT_CONTRACT)


def test_suggested_control_is_not_a_user_constraint():
    option = repeat_trial(GARDEN).past_option("pot size", "humidity")
    rows = [SimpleNamespace(role="user", id=7, content=GARDEN),
            SimpleNamespace(role="assistant", id=8, content=option.reply())]
    capture = diagnostic_capture(rows, None)
    real = {"text": "Same soil mix", "evidence_message_ids": [7]}
    invented = {"text": "Similar humidity", "evidence_message_ids": [8]}
    raw = json.dumps({"operation": "replace", "working_set": {"constraints": [real, invented]},
                      "evidence_message_ids": [7, 8]})
    notes = json.loads(capture.bind(raw))["working_set"]
    assert notes["constraints"] == [real]
    assert notes["next_check"]["evidence_message_ids"] == [8]


def test_changed_control_keeps_observation_even_if_worker_names_a_third_cause():
    from app.core.conversation.diagnostic_capture import DiagnosticCapture

    option = repeat_trial(GARDEN).past_option("pot size", "humidity")
    rows = [SimpleNamespace(role="user", id=7, content=GARDEN),
            SimpleNamespace(role="assistant", id=8, content=option.reply())]
    capture = diagnostic_capture(rows, None)
    payload = {"operation": "replace", "evidence_message_ids": [7, 8]}
    notes = json.loads(capture.bind(json.dumps(payload)))["working_set"]
    notes["suspended"] = False
    report = {"text": "The humidity changed too. The brown tips disappeared.",
              "evidence_message_ids": [9]}
    check = DiagnosticCapture(notes, {7, 8, 9}, "", report=report)
    raw = json.dumps({**payload, "diagnostic_verdict": "The humidity"})
    saved = json.loads(check.bind(raw))["working_set"]
    assert saved["check_result"] == report
    assert saved["causal_check"]["result_applies"] is False
    assert saved["decision_check"]["answer"] is None


@pytest.mark.parametrize("change", ["different goal", "edited reply", "no test"])
def test_observer_only_binds_an_exact_offered_comparison(change):
    question = AUDIO if change == "different goal" else REQUEST
    if change == "no test":
        question = REQUEST[:-1] + ", no more tests?"
    reply = check_options(REQUEST)["offline"].reply()
    if change == "edited reply":
        reply = reply.replace("local rendering", "another cause")
    rows = [SimpleNamespace(role="user", id=7, content=question),
            SimpleNamespace(role="assistant", id=8, content=reply)]
    assert diagnostic_capture(rows, None) is None


@pytest.mark.parametrize(("text", "available", "excluded"), [
    (REQUEST[:-1] + ", without opening the image?", "transfer", "offline"),
    (AUDIO[:-1] + " without recording?", "swap", "local"),
    (AUDIO[:-1] + ", with no spare?", "local", "swap"),
])
def test_withheld_method_is_absent_and_cannot_be_chosen(text, available, excluded):
    assert set(check_options(text)) == {available}
    assert not check_reply({"check": excluded}, text)
    assert check_reply({"check": available}, text)
