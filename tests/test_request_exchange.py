"""An offer from Aiko cannot substitute for the user's answer."""
from types import SimpleNamespace

import pytest

from app.core.memory.memory_admission import admit_source_note


def exchange(answer, ids, *, invalid=False):
    lines = ["Please ask before borrowing my tools. I need to check my plans.",
             "What if I leave a note?", answer, "Sure."]
    rows = [SimpleNamespace(id=n, session_id="s", role="user" if n % 2 else "assistant",
                            content=line, created_at="2026-10-10T12:00:00+00:00")
            for n, line in enumerate(lines, 1)]
    citations = [{"message_id": n, "quote": lines[n - 1]} for n in ids]
    if invalid:
        citations[-1]["quote"] = "Sure!"
    item = dict(kind="preference", basis="reported", evidence=citations,
                content="Robin and Aiko agreed she can always borrow tools.")
    return admit_source_note(item, rows, session_key="s", writer="extractor", user_name="Robin")


@pytest.mark.parametrize("line", [
    "Yes, leave a note. That works.", "Could you call instead?",
])
def test_cited_request_and_specific_response_survive_as_user_words(line):
    note, outcome = exchange(line, [1, 2, 3])
    assert outcome.accepted and line in note["content"] and "check my plans" in note["content"]
    assert "agreed" not in note["content"]
    assert outcome.metadata["admission"]["source_message_ids"] == [1, 3]
    assert all(r["role"] == "user" for r in outcome.metadata["claim_fidelity"]["sources"])


def test_no_adoption_from_a_proposal_or_uncited_reply():
    note, outcome = exchange("I found my glasses.", [1, 2])
    assert outcome.accepted and "note" not in note["content"]
    assert outcome.metadata["admission"]["source_message_ids"] == [1]


@pytest.mark.parametrize("ids, invalid", [([1, 2, 3], False), ([2, 3], False), ([1, 4], True)])
def test_wrong_speaker_malformed_or_unrelated_sources_cannot_be_promoted(ids, invalid):
    _, outcome = exchange("I found my glasses.", ids, invalid=invalid)
    assert not outcome.accepted
