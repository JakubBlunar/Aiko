import json
from threading import Event
from types import SimpleNamespace

import pytest

from app.core.conversation.lookup_request import lookup_report, saved_lookup_passages


def tool_message(payload):
    return {"role": "tool", "name": "web_search", "content": json.dumps(payload)}


class Reader:
    last_usage = SimpleNamespace(done_reason="stop")

    def __init__(self, value):
        self.value = value

    def chat_stream(self, *args, **kwargs):
        yield json.dumps(self.value)


def test_actual_source_controls_wording_and_attribution():
    snippet = "The catalogue tentatively dates the first printing to around 1910."
    url = "https://museum.example/atlas"
    tool = tool_message({"results": [{"title": "Atlas catalogue", "url": url, "snippet": snippet}]})
    report = lookup_report([tool], ())
    client = Reader({"index": 0, "coverage": "answer", "reply": "It was definitely 1910."})
    reply = report.answer(client, "When was it printed?", model="fixture", stop_event=Event())
    assert snippet in reply and "Atlas catalogue" in reply and "definitely" not in reply
    assert report.answer_source == (url, snippet)
    partial = lookup_report([tool], ())
    partial.answer(Reader({"index": 0, "coverage": "partial"}), "When was it bound?",
                   model="fixture", stop_event=Event())
    assert partial.answer_source is None
    for selection in ({"index": -1, "coverage": "answer"}, {"index": True, "coverage": "answer"},
                      {"index": 1, "coverage": "answer"}, {"index": 0, "coverage": "none"}):
        assert report.answer(Reader(selection), "When?", model="fixture",
                             stop_event=Event()) == report.unresolved


@pytest.mark.parametrize(("results", "status"), [
    ([], "don't have a source"), ([{"results": []}], "came back empty"),
    ([{"ok": False, "error": "offline"}], "couldn't complete"),
    ([{"ok": False, "error": "web_search: the local privacy filter blocked this query"}],
     "privacy filter blocked"),
])
def test_lookup_outcomes_and_independent_prior_evidence(results, status):
    messages = [{"role": "assistant", "content": "I think it was 1801."},
                {"role": "user", "content": "Was it printed in 1801?"}]
    messages.extend(map(tool_message, results))
    report = lookup_report(messages, ())
    assert status in report.unresolved and not report.sources
    messages.insert(0, {"role": "user", "content": "The printer's label says circa 1900."})
    assert lookup_report(messages, ()).sources == [
        ("Your message", "The printer's label says circa 1900."),
    ]
    assert lookup_report(messages + [{"role": "tool", "name": "recall"}], ()) is None


def test_only_visible_saved_research_is_offered_without_internal_instructions():
    text = ("In your own quiet time, you searched about the atlas. The search excerpts "
            "suggested: The atlas is a facsimile. This is saved research entry 9; read_diary "
            "can inspect its evidence.")
    claim = SimpleNamespace(text=text, cue_type="research_result", blocks={"idle_seeds_block"})
    assert saved_lookup_passages("", {}, "", [claim]) == ()
    bullet = "- The press was sold. [excerpt-backed, example.org]"
    assert saved_lookup_passages(bullet, {"7": bullet}, text, [claim]) == (
        ("My saved finding from example.org", "The press was sold."),
        ("My saved research", "The atlas is a facsimile"),
    )
