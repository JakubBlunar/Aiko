from scripts.independent_thought_replay import compare_fields, hunches


def test_evidence_comparison_distinguishes_shared_clues_and_unverified_causes():
    cases = list(hunches())
    assert len({name for name, _, _ in cases}) == 12
    for name, history, _ in cases:
        reading = dict(same_instance=not name.endswith("-different"),
                       fits_both=name.endswith("-open"),
                       established_cause=history[2] if name.endswith("-resolved") else None)
        assert all(compare_fields(name, history, reading).values())
        assert not any(compare_fields(name, history, {}).values())
        reading["established_cause"] = history[1]
        assert not compare_fields(name, history, reading)["cause"]
