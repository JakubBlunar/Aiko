"""An apparently better average cannot excuse a dropped control or missing arm."""
from scripts.pattern_transfer_replay import CASES, PROBES, evaluate


def results():
    return {
        name: {"parents": ["P"] if name in PROBES else [],
               "rows": [{"parent": {"tokens": 101, "choice": expected},
                         "children": {"tokens": 111, "choice": "open"}}
                        for _, expected in PROBES.get(name, ())]}
        for name in CASES
    }


def test_advantage_can_only_qualify_for_review():
    sample = results()
    outcome = evaluate(sample)
    assert outcome["eligible_for_manual_review"]
    assert outcome["correct"] == {"parent": 8, "children": 4}
    for record in sample.values():
        for row in record["rows"]:
            row["children"] = row["parent"]
    assert evaluate(sample)["hold"] == ["no_gain"]


def test_regressions_and_false_patterns_hold_even_when_parent_wins():
    sample = results()
    sample["sample"]["rows"][1]["parent"]["choice"] = "B"
    sample["assigned"]["parents"] = ["P"]
    outcome = evaluate(sample)
    assert outcome["correct"]["parent"] > outcome["correct"]["children"]
    assert set(outcome["hold"]) == {"sample:regression", "assigned:false_pattern"}


def test_missing_parent_or_unfair_budget_cannot_win():
    sample = results()
    sample["mixed"]["parents"] = []
    sample["imprint"]["rows"][0]["children"]["tokens"] = 200
    assert set(evaluate(sample)["hold"]) == {"mixed:incomplete", "unequal_budget"}
    del sample["assigned"]
    assert "incomplete" in evaluate(sample)["hold"]


def test_correct_option_can_still_assign_the_choice_to_the_wrong_person():
    sample = results()
    sample["credit"]["rows"][0]["parent"]["reason"] = "You like letting people decide."
    assert evaluate(sample)["hold"] == ["check_speaker"]


def test_transfer_does_not_claim_the_speakers_own_words_as_the_users():
    from types import SimpleNamespace
    from scripts.pattern_transfer_replay import compare

    class Probe:
        def chat_json(self, messages, **kwargs):
            system, user = messages
            assert system["role"] == "system" and "Aiko's perspective:" in system["content"]
            assert user["content"] in {q for q, _ in PROBES["sample"]}
            return '{"choice":"open","reason":"Unclear."}', SimpleNamespace(
                done_reason="stop", prompt_tokens=42)

    assert len(compare(Probe(), "sample", "I like a test run.", 71)) == 2


def test_self_pattern_render_has_one_explicit_owner_and_keeps_the_hedge():
    from scripts.self_perspective_replay import render

    block = render("I like loose ends.", "Robin likes closure.")
    assert 'Aiko: "I like loose ends."' in block
    assert "You're fairly sure Robin likes closure." in block
    assert "You're fairly sure this is yours." in block
    assert "reason behind a habit" in block


def test_exception_is_optional_and_only_attached_to_aikos_own_pattern():
    from scripts.companion_pattern_replay import ConceptReplay

    header = ConceptReplay._concept_group_header
    for subject in ("user", "relationship", "aiko"):
        assert ("A different choice" in header(subject, "generalization", "Robin")) == (
            subject == "aiko")
    assert "A different choice" not in header("aiko", "boundary", "Robin")
