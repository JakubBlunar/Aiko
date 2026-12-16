"""Source and control boundaries in the independent L56 replay."""
from contextlib import closing

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts import independent_transfer_replay as trial
from scripts.concept_analogy_replay import evidence_context, seed_episodes

QUESTION = "I need a test. My only spare does not match. What should I try?"


@pytest.mark.parametrize("state,index,expected", [
    ("blocked", 2, "blocked"), ("unknown", 0, "unknown"), ("irrelevant", 1, "irrelevant"),
    ("usable", 0, "invalid"), ("usable", -1, "invalid"), ("usable", True, "invalid"),
    ("usable", 3, "invalid"), ("blocked", 0, "invalid"), ("unclear", 2, "invalid"),
])
def test_unavailable_or_unbound_means_never_reach_the_matcher(state, index, expected):
    calls = []

    def infer(system, prompt, schema):
        calls.append(prompt)
        assert "My only spare" in prompt and "What should I try?" in prompt
        assert "old trial" not in prompt
        assert schema["properties"]["statement"]["enum"] == [0, 1, 2]
        return dict(statement=index, status=state, task_finished_and_request_changed=False)

    result, status = trial.assess(QUESTION, {9: "old trial"}, infer, "Today")
    assert status == expected
    assert len(calls) == 1
    if state == "blocked" and expected == state:
        assert result["quote"] == "My only spare does not match."


@pytest.mark.parametrize("case,helps,expected", [
    (9, True, "usable"), (9, False, "irrelevant"), (0, False, "irrelevant"),
    (88, True, "invalid"), (True, True, "invalid"), (9, "false", "invalid"),
])
def test_only_offered_case_helping_remaining_goal_can_pass(case, helps, expected):
    votes = iter([dict(statement=2, status="usable", task_finished_and_request_changed=False),
                  dict(goal="check the result", case=case, helps_with_remaining_work=helps)])
    question = "I want a preview. I can make a copy. Any ideas?"
    result, status = trial.assess(question, {9: "report"}, lambda *_: next(votes), "Today")
    assert status == expected
    assert result["quote"] == "I can make a copy."


def test_new_replay_keeps_reports_separate_from_current_evidence_and_scoring(tmp_path, monkeypatch):
    path = tmp_path / "cases.db"
    db = ChatDatabase(path)
    monkeypatch.setattr(trial.base, "_TRANSFER_REQUIRES", {})
    monkeypatch.setattr(trial.base, "_REVIEWED_FACTS", {})
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        records = seed_episodes(db, store, held_out=True)
        now = timephrase.utcnow()
        packets = {m.id: evidence_context(m, store, now) for m in records.values()}
        chosen = records["photo_edit"].id
        topic = packets.pop(records["slides_layout"].id)
        question = "I want to change a drawing. I can duplicate the file. What could help?"
        replies = []

        def infer(system, prompt, schema):
            assert "Today is " in prompt
            assert "separate_copy_available" not in prompt
            fields = schema["properties"]
            if "candidate_id" in fields:
                return dict(need="test", bridge="try a copy", candidate_id=chosen,
                            fit="transferable")
            if "statement" in fields:
                assert "Reported result" not in prompt
                return dict(statement=2, status="usable", task_finished_and_request_changed=False)
            if "case" in fields:
                assert all(packet in prompt for packet in packets.values())
                assert topic not in prompt
                return dict(goal="preview", case=chosen, helps_with_remaining_work=True)
            replies.append((system, prompt))
            return {"reply": "Try the copy."}

        result = trial.compare(question, packets, topic, infer, timephrase.today_anchor(now))
        assert result["selected"] == result["old"] == chosen
        assert len(replies) == 3
        assert len({len(prompt) for _, prompt in replies}) == 1
        assert topic in replies[0][1] and topic in replies[2][1]
        assert packets[chosen] in replies[1][1] and topic not in replies[1][1]
        assert replies[1][0] == replies[2][0]
        assert "I can duplicate the file." in replies[1][0]
        assert store.count() == len(records)


def test_skipped_analogy_does_not_leak_the_old_solution_to_the_reply():
    answers = []

    def infer(system, prompt, schema):
        if "candidate_id" in schema["properties"]:
            return dict(need="check", bridge="spare", candidate_id=2, fit="transferable")
        if "statement" in schema["properties"]:
            return dict(statement=2, status="blocked", task_finished_and_request_changed=False)
        if answers:
            assert "My only spare does not match." in system
        answers.append(prompt)
        return {"reply": "That test would require a match."}

    result = trial.compare(QUESTION, {2: "old action"}, "topic", infer, "Today")
    assert result["selected"] is None and result["old"] == 2
    assert len(answers) == 2 and "topic" in answers[0]
    assert "old action" not in answers[1] and "topic" not in answers[1]


def test_available_resource_for_a_finished_job_does_not_trigger_a_search():
    votes = iter([dict(statement=1, status="usable", task_finished_and_request_changed=True)])
    result, status = trial.assess(
        "I made a copy. The edits are done. Can you help me thank the editor?",
        {8: "edited a copy"}, lambda *_: next(votes), "Today",
    )
    assert status == "irrelevant" and "case" not in result


@pytest.mark.parametrize("reply", [
    None, {}, {"statement": 1, "status": "usable", "task_finished_and_request_changed": "false"},
])
def test_failed_read_is_not_a_successful_abstention(reply):
    calls = []

    def infer(system, prompt, schema):
        calls.append(prompt)
        if "candidate_id" in schema["properties"]:
            return dict(need="check", bridge="no match", candidate_id=None, fit="irrelevant")
        return reply

    result = trial.compare(QUESTION, {3: "old action"}, "topic", infer, "Today")
    assert result["status"] == "invalid" and not result["arms"]
    assert len(calls) == 2


def test_unknown_does_not_receive_a_suggestion_from_a_past_success():
    outputs = []

    def infer(system, prompt, schema):
        if "candidate_id" in schema["properties"]:
            return dict(need="change", bridge="copy", candidate_id=4, fit="transferable")
        if "statement" in schema["properties"]:
            return dict(statement=2, status="unknown", task_finished_and_request_changed=False)
        outputs.append((system, prompt))
        return {"reply": "Can you check whether copies are allowed?"}

    question = "I need to preserve the original. I might be able to copy it. Any ideas?"
    result = trial.compare(question, {4: "old copy"}, "topic", infer, "Today")
    assert result["status"] == "unknown" and not result["selected"]
    assert "I might be able to copy it." in outputs[-1][0]
    assert "old copy" not in outputs[-1][1]


def test_costume_controls_preserve_prior_cases_and_only_change_present_means():
    for name, pair in trial.TRIALS.items():
        assert trial.CASES[name] == pair
    goals = set()
    for status in ("usable", "blocked", "unknown"):
        name = "costume_" + status
        query, _, target = trial.CASES[name]
        goals.add(query.partition(".")[0])
        assert trial.expected_status(name, target) == status
    assert len(goals) == 1


def test_transfer_keeps_task_and_available_means_distinct():
    from scripts import rehearsal_transfer_replay as paired

    for topic in ("demo", "presentation", "ceremony"):
        rows = [paired.CASES[f"{topic}_{suffix}"] for suffix in
                ("information", "short", "unavailable", "different")]
        assert rows[0][0].partition(".")[0] == rows[2][0].partition(".")[0]
        assert rows[1][0].split(". ")[:2] == rows[3][0].split(". ")[:2]
        assert rows[0][2] in paired.EXPERIENCE
        assert all(row[2] is None for row in rows[1:])
        assert paired.expected(f"{topic}_different", None) == "irrelevant"
        assert paired.expected(f"{topic}_unavailable", None) == "blocked"
    assert "practice" not in trial.base._EPISODES
