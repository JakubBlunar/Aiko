"""An utterance date, the day someone planned and the outcome are separate evidence."""
from types import SimpleNamespace

import pytest

from app.core.infra import timephrase
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.reported_timing import collective_reminder, plan_context


def test_collective_cues_only_use_selected_testimony():
    def row(words, role="user"):
        return SimpleNamespace(content=words, role=role)

    plan = "We'll take the train once the line reopens."
    idea = "Maybe we could take the train once the line reopens."
    result = "We took the train on Tuesday."
    assert not collective_reminder([
        row(plan, "assistant"), row(result, "assistant"),
        row("My friends will take the train once the line reopens."),
        row("We'll be late if the bus breaks down."),
        row("The line reopened on Monday."), row("Could we take the train?"),
        row("I took the train on Tuesday."), row("We took a break."),
    ])
    both = collective_reminder([row(plan), row(idea), row(result)])
    assert both.count("conditional group") == 1
    assert "proposal tentative" in both and "past_event" in both
    assert plan not in both and result not in both


def verdict(text, proposed, *, quote=None, basis='reported'):
    row = SimpleNamespace(id=1, session_id="s", role="user", content=text,
                          created_at="2026-11-22T12:00:00+00:00")
    proposal = dict(kind="event", content=proposed, basis=basis, temporal_type="past_event",
                    evidence=[dict(message_id=1, quote=quote or text)])
    return admit_source_note(proposal, [row], session_key="s", writer="extractor",
                             user_name="Mira")


def test_tomorrow_is_relative_to_the_cited_turn_and_stays_a_plan():
    text = "I'm collecting the parcel tomorrow."
    note, result = verdict(text, "Mira plans to collect the parcel tomorrow.")
    assert result.accepted and note["temporal_type"] == "future_plan"
    assert "2026-11-23" in note["content"] and not timephrase.has_relative_deictic(note["content"])
    fidelity = result.metadata["claim_fidelity"]
    assert fidelity["precision"] == "day" and fidelity["quote"] == "tomorrow"
    assert fidelity["sources"][0]["quote"] == text
    assert "2026-11-23" in plan_context(text, "2026-11-22T12:00:00+00:00")


@pytest.mark.parametrize("proposed", [
    "Mira is collecting the parcel later.", "Mira plans to collect the parcel and open it.",
])
def test_later_has_no_date_and_no_extra_steps(proposed):
    note, result = verdict("I'm collecting the parcel later.",
                           proposed)
    assert result.accepted and note["temporal_type"] == "future_plan"
    assert "open" not in note["content"] and "no date" in note["content"]
    assert result.metadata["claim_fidelity"]["event_time"] is None


@pytest.mark.parametrize("text", [
    "I'm collecting the parcel tomorrow if I can.",
    "She said I'm collecting the parcel tomorrow.",
    "I'm not collecting the parcel tomorrow.",
    "I'm thinking of collecting the parcel tomorrow.",
    "I'm collecting the parcel tomorrow?",
    "I'm imagining collecting the parcel tomorrow.",
    "I'm collecting the parcel tomorrow. Actually, that's cancelled.",
])
def test_never_rescue_a_condition_or_a_negative_as_a_plan(text):
    _, result = verdict(text, "Mira plans to collect the parcel tomorrow.")
    assert not result.accepted
    assert not plan_context(text, "2026-11-22T12:00:00+00:00")


def test_an_independent_preference_survives_a_mixed_proposal():
    text = "I ordered a notebook today. I generally prefer blank pages."
    note, result = verdict(text, "Mira ordered a notebook today and prefers blank pages.")
    assert result.accepted and note["temporal_type"] == "preference"
    assert note["content"] == "Mira said, “I generally prefer blank pages.”"
    assert result.metadata["admission"]["evidence"][0]["quote"] == "I generally prefer blank pages."
    _, result = verdict(text, "Mira likes notebooks today.", quote="I ordered a notebook today.")
    assert not result.accepted


def test_recall_distinguishes_the_plan_from_when_it_was_said():
    from app.core.memory.recalled_report import RecalledReport

    report = RecalledReport("user", "I'm taking the lamp tomorrow.",
                            "2026-11-22T12:00:00+00:00", "", None, {})
    text = report.render("Mira", "message")
    assert "2026-11-22" in text and "Planned for Monday 2026-11-23" in text
    assert "can't tell" in text and "took place" not in text


def test_stated_plan_label_only_supports_a_full_verbatim_plan():
    text = "I'm collecting the parcel tomorrow."
    note, outcome = verdict(text, "Mira plans to collect it and return it tomorrow.",
                            basis="stated plan")
    assert outcome.accepted and "return" not in note["content"]
    _, outcome = verdict(text, "Mira plans to collect it tomorrow.",
                         quote="the parcel", basis="stated plan")
    assert not outcome.accepted


@pytest.mark.parametrize("line", [
    "We'll book the studio once the band agrees.",
    "I'll book the studio as soon as I get paid.",
    "I'll book the studio when I have permission.",
    "I'll book the studio whenever the band is ready.",
    "We'll book the studio if it opens.",
])
def test_a_partial_quote_cannot_turn_a_dependency_into_an_obligation(line):
    from app.core.memory.promise_evidence import ownership_refusal

    assert ownership_refusal("book the studio", line) == "conditional_not_unconditional"
    assert not ownership_refusal("book the studio", line, allow_conditional=True)
    for plain in ("I'll book the studio.", "I'll book the studio once.",
                  "I'll book the studio once a month."):
        assert not ownership_refusal("book the studio", plain)


@pytest.mark.parametrize(("lead", "scope"), [
    ("We'll", "future_plan"), ("We will", "future_plan"),
    ("Maybe we could", "past_event"), ("We might", "past_event"),
])
def test_preserve_collective_speaker_and_modality(lead, scope):
    line = lead + " take the train once the line reopens."
    note, outcome = verdict(line, "Mira will take the train.")
    assert outcome.accepted and line in note["content"]
    assert note["temporal_type"] == scope
    assert outcome.metadata["claim_fidelity"]["event_time"] is None
    assert ("possibility" in note["content"]) == (scope == "past_event")


@pytest.mark.parametrize("who", ["My friends", "The local team", "My friends and I"])
def test_named_group_is_reported_without_rewriting_the_membership(who):
    line = who + " will take the train once the line reopens."
    note, outcome = verdict(line, "Mira and Aiko will take the train once the line reopens.")
    assert outcome.accepted, outcome.metadata
    assert note["content"] == f'Mira said, “{line}”'
    assert note["temporal_type"] == "past_event"
    assert note["evidence"] == [dict(message_id=1, quote=line)]
    assert outcome.metadata["claim_fidelity"]["event_time"] is None


def test_named_group_requires_an_entire_condition_and_no_relative_time():
    from app.core.memory.reported_timing import anchored_note, named_conditional

    assert not named_conditional("My friends might take the train.")
    assert not named_conditional("My friends will take the train if it opens tomorrow.")
    assert not named_conditional("Will my friends take the train if it opens?")
    assert not named_conditional("We'll take the train if it opens.")
    line = "My friends will take the train if the line reopens."
    row = SimpleNamespace(id=1, session_id="s", role="user", content=line)
    partial = dict(kind="event", content="Mira might take the train.",
                   evidence=[dict(message_id=1, quote="take the train")])
    assert anchored_note(partial, [row], "s", "Mira") is partial


@pytest.mark.parametrize("line", [
    "The parcel arrived on Thursday.", "Our local pool reopened on Tuesday.",
    "The fog cleared on Sunday.",
])
def test_a_dated_change_does_not_confirm_a_separate_event(line):
    note, outcome = verdict(line, "Mira confirmed her friends finished their project on Friday.")
    assert outcome.accepted, outcome.metadata
    assert note["content"] == f'Mira said, “{line}”'
    assert note["event_time_evidence"] == dict(message_id=1, quote=line.split()[-1][:-1])


@pytest.mark.parametrize("line", [
    "The shop might be closed on Sunday.", "The shop never opened on Sunday.",
    "The shop closed on Sunday, so we stayed home.", "The shop closed on Sunday?",
])
def test_dated_change_requires_a_single_confirmed_update(line):
    from app.core.memory.reported_timing import dated_action

    row = SimpleNamespace(id=1, session_id="s", role="user", content=line)
    note = dict(kind="event", temporal_type="past_event", content="Mira mentioned a shop.",
                evidence=[dict(message_id=1, quote=line)])
    assert dated_action(note, [row], "s", "Mira") is note


def test_a_condition_about_completion_is_not_an_assertion_of_completion():
    source = "We'll start if the renovations are finished."
    note, outcome = verdict(source, "Mira will start after renovations.")
    assert outcome.accepted and source in note["content"]
    from app.core.memory.claim_fidelity import refusal

    assert refusal("Mira finished the renovations if possible.", [source], "reported")
    assert refusal(note["content"] + " They are finished.", [source], "reported")


@pytest.mark.parametrize("basis", ["reported", "stated"])
def test_looking_forward_to_one_part_keeps_the_whole_dated_plan(basis):
    priority = "I'm excited about meeting the weaver more than buying cloth."
    text = "I'm visiting the fair on Monday. " + priority
    note, outcome = verdict(text, "Mira prioritizes meeting weavers.", quote=priority, basis=basis)
    assert outcome.accepted and note["temporal_type"] == "future_plan"
    assert text in note["content"] and "2026-11-23" in note["content"]
    assert outcome.metadata["claim_fidelity"]["sources"][0]["quote"] == text


@pytest.mark.parametrize("extra", [
    "I usually prefer meeting the weaver.", "I may take the bus.",
    "I'm excited about the boats if it stays dry.", "I always look forward to seeing Tess.",
])
def test_one_plan_does_not_absorb_a_habit_or_condition(extra):
    text = "I'm visiting the fair on Monday. " + extra
    note, _ = verdict(text, "Mira mentioned the fair.", quote=extra)
    assert "described a plan" not in note["content"]


def test_trying_an_activity_as_the_anticipated_part_is_not_a_tentative_date():
    source = "I'm attending camp on Tuesday. The part I care about is trying canoeing."
    note, outcome = verdict(source, "Mira enjoys canoeing.")
    assert outcome.accepted and note["temporal_type"] == "future_plan"
    assert source in note["content"]


def test_conditional_reply_distinguishes_ideas_and_dates_without_directing_a_choice():
    from app.core.conversation.personal_account import choice_recall_prompt

    def prompt(line):
        original = [{"role": "user", "content": line}]
        result = choice_recall_prompt(original, line)
        assert original[0]["content"] == line
        return result[0]["content"][len(line):]

    assert "possibility" in prompt("We may rehearse if the studio opens.")
    assert "conditional plan" in prompt("We'll rehearse if the studio opens.")
    assert "reminder" in prompt("Did we decide on a rehearsal? Did we set a day?")
    assert not prompt("We rehearsed once.")
    assert not prompt("Did we plan a rehearsal? Please set a reminder.")


def test_reminder_request_is_not_a_forward_plan():
    text = "Please remind me at noon to see whether tickets are available."
    row = SimpleNamespace(id=1, session_id="s", role="user", content=text)
    item = dict(content="Mira will get tickets at noon.", kind="event",
                temporal_type="future_plan", basis="reported",
                evidence=[dict(message_id=1, quote=text)])
    _, outcome = admit_source_note(item, [row], session_key="s", writer="extractor")
    assert not outcome.accepted
