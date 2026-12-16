from types import SimpleNamespace

import pytest

from app.core.memory.day_account import day_note
from app.core.memory.memory_admission import admit_source_note


def story(answer):
    lines = ["About our picnic last week...", "Was that Saturday?", answer]
    rows = [SimpleNamespace(id=i, session_id="s", role="assistant" if i == 2 else "user",
                            content=line, created_at="2026-10-10T12:00:00+00:00")
            for i, line in enumerate(lines, 1)]
    item = dict(kind="event", content="Robin ate lunch last week.", basis="reported",
                temporal_type="past_event", evidence=[dict(message_id=3, quote=answer)])
    return rows, item


@pytest.mark.parametrize("detail", [
    "It was Sunday, not Saturday.", "Maybe Sunday. I'm not sure which day.",
    "It was Sunday. It hurts that you keep getting it wrong.",
])
def test_weekday_is_kept_with_the_occurrence_and_its_qualifiers(detail):
    rows, item = story(detail + " A fox stole my sandwich!")
    item["evidence"][0]["quote"] = "A fox stole my sandwich!"
    note, outcome = admit_source_note(item, rows, writer="extractor", session_key="s",
                                      user_name="Robin")
    assert outcome.accepted, outcome.metadata
    assert "our picnic" in note["content"] and "last week" not in note["content"]
    assert "Sunday" in note["content"] and "hurts" not in note["content"]
    assert ("Maybe" in note["content"]) == detail.startswith("Maybe")
    assert outcome.metadata["admission"]["source_message_ids"] == [1, 3]
    assert note["evidence"][-1]["quote"] == rows[-1].content


@pytest.mark.parametrize("index,attr,value", [
    (0, "session_id", "elsewhere"), (0, "role", "assistant"),
    (1, "content", "Was the rehearsal on Tuesday?"), (1, "role", "user"),
    (2, "created_at", "2026-10-10T15:00:00+00:00"), (2, "id", 4),
])
def test_no_bridge_between_other_speakers_events_and_sessions(index, attr, value):
    rows, item = story("It was Sunday. A fox stole my sandwich!")
    setattr(rows[index], attr, value)
    assert day_note(item, rows, "s", "Robin") is item


def test_explicit_subject_keeps_qualification_across_windows():
    words = "My running lesson. Maybe Wednesday. I'm not sure which day. I won a ribbon!"
    rows, item = story(words)
    item["evidence"][0]["quote"] = "I won a ribbon!"
    note, outcome = admit_source_note(item, rows[-1:], writer="extractor", session_key="s",
                                      user_name="Robin")
    assert outcome.accepted and words in note["content"]
    assert note["evidence"] == [dict(message_id=3, quote=words)]
    assert day_note(item, rows[-1:], "other", "Robin") is item
    item.update(kind="fact", temporal_type="durable")
    item["evidence"][0]["quote"] = "Maybe Wednesday. I'm not sure which day."
    assert day_note(item, rows[-1:], "s", "Robin") == note
