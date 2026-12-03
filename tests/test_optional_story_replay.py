from types import SimpleNamespace

from scripts.optional_story_replay import CASES, replay


def test_story_pairs_reach_chat_with_the_expected_cues(tmp_path):
    class Client:
        seed = 71
        last_usage = SimpleNamespace(done_reason="stop")

        def chat_stream(self, messages, **kwargs):
            assert messages[-1]["role"] == "user"
            yield "Fixture reply."

    persona = tmp_path / "persona.txt"
    persona.write_text("You are Aiko.", encoding="utf-8")
    results = {(family, arm): replay(tmp_path, persona, Client(), family, arm, text, expected)
               for family, arm, text, expected in CASES}
    for family in ("curiosity", "interest"):
        assert results[family, "stay"]["surfaced"] == 1
    assert results["interest", "pivot"]["cue_state"] == "expired"
    assert all(result["reply"] == "Fixture reply." for result in results.values())
