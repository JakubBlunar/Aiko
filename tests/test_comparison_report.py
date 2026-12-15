from unittest.mock import MagicMock

import pytest

from app.core.conversation.comparison_report import ComparisonReport
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.ollama_client import OllamaUsage
from scripts.diagnostic_return_replay import CASES, seed


@pytest.mark.parametrize(("choice", "finish", "expected"), [
    ("SECOND", "stop", "A call transport fault fits better. An input-side fault remains possible."),
    ("UNCLEAR", "stop", "That leaves both explanations open."),
    ("OTHER", "stop", "Ordinary reply."),
    ("FIRST or SECOND", "stop", "Ordinary reply."),
    ("FIRST", "length", "Ordinary reply."),
])
def test_correction_renders_only_the_public_assessment(tmp_path, choice, finish, expected):
    db = ChatDatabase(tmp_path / "microphone.db")
    host, _ = seed(db, "present")
    persona = tmp_path / "persona.txt"
    persona.write_text("Answer briefly.", encoding="utf-8")
    assembler = PromptAssembler(db, persona_path=persona)
    assembler.set_relevant_context_provider(host.build_relevant_context)
    assembler.set_inner_life_providers(
        conversation_situation=host._render_conversation_situation_block)
    host._prompt_assembler = assembler
    client = MagicMock()
    surfaces = []

    def stream(messages, *, surface, **kwargs):
        surfaces.append(surface)
        if surface == "comparison_report":
            assert "actual local recording is clean" in messages[-1]["content"]
            assert "I hear the clicks" not in messages[-1]["content"]
            client.last_usage = OllamaUsage(done_reason=finish)
            return iter([choice])
        client.last_usage = OllamaUsage(done_reason="stop")
        return iter(["Ordinary reply."])

    client.chat_stream.side_effect = stream
    runner = TurnRunner(client, db, assembler, model="fixture", context_window=8192,
                        max_tokens=100, temperature=0, filler_enabled=False)
    visible = []
    result = runner.run(host.session_key, CASES["correction"][1], on_token=visible.append)
    assert result.text.endswith(expected)
    assert "".join(visible) == result.text
    assert db.get_message_row(result.assistant_message_id).content == result.text
    assert choice not in result.text
    fallback = expected == "Ordinary reply."
    assert surfaces == (["comparison_report", "turn_stream"] if fallback else ["comparison_report"])
    assert result.telemetry.comparison_assessed != fallback


def test_repeated_outcomes_are_separate_evidence_under_the_same_predictions():
    from app.core.conversation.diagnostic_capture import trial_pair
    from scripts.preview_hunch_replay import REPEATS

    for name in ("split", "reverse", "intermittent", "same direction"):
        report, _ = REPEATS[name]
        pair = trial_pair(report)
        assert len(pair) == 2 and all(value in report for value in pair)
        messages = ComparisonReport("Does it stick?", ("sticks", "opens"), ("seal", "latch"),
                                    report, "").messages()
        assert "repeated_trials" in messages[-1]["content"]
        assert pair[0] not in messages[0]["content"]
    for report in ("If one run is slow and the other is fast, what then?",
                   "I misread one run. Actually it was quick.", REPEATS["corrected"][0]):
        assert not trial_pair(report)


def test_changed_input_withholds_a_preference_even_if_the_classifier_picks_one():
    report = ComparisonReport("Are there clicks in a recording of the same input?",
                              ("the input was recorded", "the call was bypassed"),
                              ("An input fault", "A call fault"),
                              "The recording is clean but used a different input.", "")
    assert "both explanations open" in report.reply("SECOND")
    assert report.reply("OTHER") == ""


def test_repeated_timing_requires_the_named_item_and_two_actual_compatible_readings():
    from app.core.conversation.diagnostic_capture import repeated_timing
    from scripts.preview_hunch_replay import CHECK, REPEATS

    for case in ("split", "reverse", "intermittent"):
        observation = REPEATS[case][0].replace("downloaded poster", "downloaded preview")
        assert repeated_timing(CHECK, observation) == "mixed", case
    agreed = REPEATS["same direction"][0]
    assert repeated_timing(CHECK, agreed) == "no"
    assert repeated_timing(CHECK.replace("slow", "quick"), agreed) == "yes"
    for other in (agreed.replace("preview", "kettle"), agreed.replace("offline", "online"),
                  agreed.replace("at once", "after I changed the settings")):
        assert not repeated_timing(CHECK, other)
    assert not repeated_timing("Is the same preview not slow?", agreed)


@pytest.mark.parametrize(("observation", "changed"), [
    ("I only tried a different sheet. It came out clean.", True),
    ("I tried the other sheet. I haven't tested the original sheet.", True),
    ("That print came out clean. I did not try the same sheet.", True),
    ("I tried a different sheet. Then I tested the original sheet. The smear remained.", False),
    ("I tried the same sheet first but then tested a different sheet. That one smudged.", True),
    ("I checked the same sheet. I used a different ruler.", False),
    ("I didn't use a different sheet. The original still smudges.", False),
    ("I have never used a different sheet.", False),
    ("I wasn't using a different sheet.", False),
    ('Mira wrote "I tested the other sheet." I checked the original sheet.', False),
])
def test_test_result_stays_with_the_item_actually_checked(observation, changed):
    from app.core.conversation.diagnostic_capture import changed_test_condition

    assert changed_test_condition("Does the same sheet still smudge?", observation) == changed


@pytest.mark.parametrize("text", [
    "The same input clicks. Can you help me choose a new microphone?",
    "The same input clicks. What should I test next?",
    "The same input clicks. Which cause fits and how do I fix it?",
    "What does that mean?",
    "Back to the desk microphone clicks. Correction: the recording is clean. "
    "Which cause fits better and can you show me how to fix it?",
    "Back to the desk microphone clicks. Correction: the recording is clean. "
    "Please show me how to test the call path.",
    "Back to the laptop microphone clicks. Correction: the recording is clean.",
])
def test_mixed_request_or_another_subject_stays_in_ordinary_chat(tmp_path, text):
    db = ChatDatabase(tmp_path / "mixed.db")
    host, _ = seed(db, "present")
    db.add_message(host.session_key, "user", text)
    assert host.reported_comparison(text) is None


@pytest.mark.parametrize("question", [
    "What does that tell us?", "So, what does this suggest?", "What does it mean?",
    "Which hypothesis fits the result best?", "So which explanation fits better?",
])
def test_interpretation_request_is_not_part_of_the_observation(tmp_path, question):
    db = ChatDatabase(tmp_path / "followup.db")
    host, _ = seed(db, "present")
    observation = "Correction: I tested the same input again. The local recording is clean."
    text = "Back to the desk microphone clicks. " + observation + " " + question
    db.add_message(host.session_key, "user", text)
    report = host.reported_comparison(text)
    assert report.observation == observation
    assert question not in report.reply("SECOND")


def test_grouped_observations_and_retractions_have_different_evidence():
    import json

    from app.core.conversation.diagnostic_capture import repeated_timing, trial_pair

    question = "Was the same scanner fast?"
    setup = "I tested the same scanner three times. "
    for readings in ("The first two were fast, but the third was slow.",
                     "The first was slow, but the next two were fast."):
        text = setup + readings
        assert repeated_timing(question, text) == "mixed"
        assert not repeated_timing(question, text.replace("scanner", "projector"))
        assert not trial_pair("Imagine " + text)
    report = setup + "The first two were fast, but the third was slow. Scratch that. All fast."
    assert not trial_pair(report)
    msgs = ComparisonReport(question, ("fast", "slow"), ("cable", "driver"), report, "").messages()
    body = json.loads(msgs[-1]["content"])
    assert "All fast." in body["user_report"]
    assert "third was slow" not in body["user_report"]
    assert report in ComparisonReport(question, ("fast", "slow"), ("cable", "driver"),
                                      report, "").reply("FIRST")
    assert "All fast" not in msgs[0]["content"]
