import hashlib
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.world.writing_practice import practice_answer
from scripts.draft_passage_replay import cases, trial


@pytest.mark.parametrize("fixture", list(cases()), ids=lambda case: case[0])
def test_reopened_passage_in_normal_chat(tmp_path, fixture):
    client = Mock()
    answer = trial(tmp_path, client, *fixture)
    client.chat_stream.assert_not_called()
    expected = {
        "cut": ("last train arrived", "cup of tea went cold"),
        "ending_only": ("first line stayed the same",),
        "single": ("only have one saved version",),
        "missing": ("can't find",),
        "restored": ("tried a different", "went back"),
        "other_ending": ("between the reeds", "out to sea"),
        "still_changed": ("last train arrived", "cup of tea went cold"),
        "still_same": ("first line stayed the same",),
        "back_again": ("tried a different", "went back"),
        "last_sentence": ("between the reeds", "out to sea"),
        "first_only": ("Mara climbed", "A towel lay"),
        "inner_only": ("first sentence stayed",),
        "last_only": ("Every face", "One face"),
    }
    assert all(fragment in answer for fragment in expected[fixture[0]])
    assert "sha256" not in answer and "revision:" not in answer


def work(title, original, latest):
    rows = [dict(title=name, text=text, revision=i, at="2026-03-01", author="aiko",
                 mode="creative_fiction", form="short_scene",
                 text_sha256=hashlib.sha256(text.encode()).hexdigest())
            for i, (name, text) in enumerate(((title, original), ("New title", latest)), 1)]
    return SimpleNamespace(state={"creation_schema": 1, "revisions": rows})


def test_title_alone_cannot_choose_between_similar_works_or_validate_a_broken_chain():
    first = work("Flood", "Rain fell. The roof held.", "Rain fell. The roof leaked.")
    second = work("Flood", "I ran.", "I swam.")
    question = "What changed in the opening of Flood?"
    assert "first sentence stayed" in practice_answer(question, lambda: [first]).reply
    assert "Which one" in practice_answer(question, lambda: [first, second]).reply
    ask = "Did you rewrite the ending of New title?"
    assert "leaked" in practice_answer(ask, lambda: [first]).reply
    first.state["revisions"][0]["author"] = "user"
    second.state["revisions"][0]["text"] = "A replacement."
    assert "can't find" in practice_answer(ask, lambda: [first, second]).reply


def test_ordinary_talk_and_new_work_do_not_get_a_draft_recap():
    provider = Mock(return_value=[])
    for text in ("I loved the opening.", "Please rewrite the ending of Flood.",
                 "Could you change how Flood ends?", "Does Flood still start the same way? Why?",
                 "Did you change the opening of Flood? Can you show me the whole thing?"):
        assert not practice_answer(text, provider).guidance
    provider.assert_not_called()
    assert not practice_answer("How did the ending of that film change?", provider).guidance
    assert not practice_answer("Does that film still end like it used to?", provider).guidance


def test_single_line_prose_and_literal_line_requests_have_distinct_scopes():
    item = work("Flow", "The sun rose. They ate.", "The sun rose. They slept.")
    assert "stayed the same" in practice_answer(
        "Have you tried a different opening for Flow?", lambda: [item]).reply
    answer = practice_answer("Did you change the first line of Flow?", lambda: [item]).reply
    assert "They ate." in answer and "They slept." in answer
