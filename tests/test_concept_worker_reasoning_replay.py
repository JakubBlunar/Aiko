import json
from unittest.mock import Mock

import numpy as np
import pytest

from scripts.concept_worker_reasoning_replay import grounding_edges_match, prompt_id, trial


@pytest.mark.parametrize(("content", "finish", "complete"), [
    ('{"concepts":[]}', "stop", True),
    ('{"concepts":[', "length", False),
    ('{"wrong_key":[]}', "stop", False),
])
def test_empty_storage_distinguishes_decline_from_unusable(tmp_path, content, finish, complete):
    http = Mock()
    response = http.post.return_value
    response.status_code = 200
    response.ok = True
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.iter_lines.return_value = [json.dumps({
        "message": {"content": content}, "done": True, "done_reason": finish,
        "eval_count": 8,
    })]
    vectors = Mock()
    vectors.embed.return_value = np.array([1.0, 0.0], dtype=np.float32)
    result = trial(tmp_path / "fiction.db", http, vectors, "thin", seed=1, think=False)
    assert result["stored"] == []
    assert result["complete"] is complete
    assert result["attempts"][0]["finish"] == finish
    assert result["attempts"][0]["thinking_chars"] is None


def test_pair_identifier_ignores_only_thinking_mode():
    payload = {"model": "local", "messages": [], "options": {"seed": 71, "num_predict": 8192}}
    assert prompt_id({**payload, "think": False}) == prompt_id({**payload, "think": True})
    for changed in ({"messages": ["different"]}, {"options": {"num_predict": 4096}}):
        assert prompt_id(payload) != prompt_id({**payload, **changed})


def test_stored_correction_requires_both_memory_edges_on_the_same_concept():
    def matches(sources):
        return grounding_edges_match({"case": "attributed_correction",
                                      "stored": [{"sources": edges} for edges in sources]})

    assert matches([[("memory", "1"), ("memory", "2")]])
    assert not matches([[("memory", "1"), ("cluster", "2")]])
    assert not matches([[("memory", "1")], [("memory", "2")]])
