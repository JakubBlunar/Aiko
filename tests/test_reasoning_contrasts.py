"""Keep the fictional contrasts comparable in choice_chat_replay's dated-cases mode."""
from collections import Counter

from scripts import reasoning_contrasts as cases


def test_each_item_has_two_distinct_inputs_and_no_unexpanded_slots():
    assert cases.PRACTICAL + cases.SHARED + cases.JUDGMENT == cases.CASES
    labels = set()
    for group in (cases.CASES, cases.IN_VIEW, cases.WORDING):
        counts = Counter()
        inputs = set()
        for label, rows, question, expected in group:
            assert label not in labels
            labels.add(label)
            counts[label.split("-")[0]] += 1
            assert question and expected and "{}" not in question
            for day, role, content in rows:
                assert day is None or 1 <= day < 22
                assert role in ("user", "assistant")
                assert content and "{}" not in content
            inputs.add((tuple(rows), question))
        assert set(counts.values()) == {2}
        assert len(inputs) == len(group)
    assert len(cases.CASES) == 50


def test_visibility_control_changes_only_session_placement():
    baseline = {label: (rows, question, expected)
                for label, rows, question, expected in cases.CASES}
    archived = {label for label, (rows, _, _) in baseline.items()
                if any(day is not None for day, _, _ in rows)}
    for label, recent, question, expected in cases.IN_VIEW:
        key = label.removesuffix("-recent")
        archived.remove(key)
        rows, ask, target = baseline[key]
        assert (question, expected) == (ask, target)
        assert recent == [(None, role, content) for _, role, content in rows]
    assert not archived
