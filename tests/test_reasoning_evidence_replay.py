import json
from unittest.mock import Mock, patch

import numpy as np
import pytest
import requests

from app.core.infra import timephrase
from scripts.reasoning_evidence_replay import (
    ARMS, CASES, MODEL, NOW, ReplayModel, ReplaySession, assess, episode,
)


@pytest.mark.parametrize("arm", ARMS)
def test_real_selector_and_transport_boundary_with_scripted_answer(tmp_path, arm):
    fact, key, distractor, _ = CASES["label"]
    embedder = Mock()
    embedder.embed.return_value = np.array([1, 0, 0, 0], dtype=np.float32)
    bodies = []

    def respond(url, **kwargs):
        body = json.dumps(kwargs["json"]["messages"])
        bodies.append(body)
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({
            "message": {"content": key if key in body else "UNKNOWN"},
            "done": True, "done_reason": "stop", "prompt_eval_count": 123, "eval_count": 4,
        }).encode()
        response._content_consumed = True
        return response

    with (ReplaySession() as session, patch.object(session, "post", respond),
          timephrase.scoped_now(lambda: NOW)):
        result = episode(tmp_path, ReplayModel(session, MODEL, 71), embedder, "label", arm)
    assert len(bodies) == 1 and distractor in bodies[0]
    assert (fact in bodies[0]) == (arm == "ordinary")
    assert result["path_ok"] and result["reply_ok"] and result["completed"]
    assert result["candidate"] == (arm != "absent")
    assert result["retrieved"] == (arm in {"ordinary", "omit_assembly"})
    assert result["sent"] == [arm == "ordinary"]
    assert result["input_tokens"] == 123 and result["output_tokens"] == 4
    assert result["cached"] is None and result["reasoning"] is None


def test_included_but_wrong_and_unsupported_guesses_are_distinct():
    wrong = assess("ordinary", True, True, "ROV-731", "KET-482")
    assert wrong["stage"] == "reply" and wrong["path_ok"] and not wrong["reply_ok"]
    guess = assess("omit_assembly", True, False, "KET-482", "KET-482")
    assert guess["stage"] == "assembly" and guess["path_ok"] and not guess["reply_ok"]
    missing = assess("ordinary", False, False, "UNKNOWN", "KET-482")
    assert missing["stage"] == "retrieval" and not missing["path_ok"] and missing["reply_ok"]
