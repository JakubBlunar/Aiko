"""Confirmations lose their authority when the actual answer is edited."""
from contextlib import closing
import json
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.concepts.hypothesis_graduation import register_answer_sources
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.hunch_retraction_replay import trial


class Judge:
    def chat_stream(self, messages, **kwargs):
        quote = messages[-1]["content"].split("THEIR REPLY: ")[-1]
        yield json.dumps(dict(evidence=quote, verdict="CONFIRM"))


def test_retraction_reaches_the_lane_and_dependent_after_reopen(tmp_path, capsys):
    vector = SimpleNamespace(embed=lambda _: np.array([1., 0.], dtype=np.float32))
    trial(tmp_path, Judge(), SimpleNamespace(seed=1, model="fixture"), vector)
    output = capsys.readouterr().out.splitlines()
    rows = [json.loads(line) for line in output if line.startswith("{")]
    assert len(rows) == 12
    for row in rows:
        _, total, threshold, edits = row["case"].split("-")
        remaining = int(total) - int(edits)
        assert row["historical"] == int(total)
        assert row["current"] == remaining
        assert row["asks"] == 1 and not row["eligible"]
        if int(total) < int(threshold):
            assert row["lane"] == ([remaining] if remaining else [])
            assert row["offered_credence"] == ([0.75] if remaining else [])
        else:
            assert row["tracked"] and row["valid"] == remaining
            assert row["viable"] == row["child"] == bool(remaining)
            if not remaining:
                assert row["after"] != "active"
                assert row["dependent"] != "active"


@pytest.mark.parametrize("kind", ["taste", "boundary"])
def test_a_single_confirmation_cannot_replace_a_required_conjunction(tmp_path, kind):
    path = tmp_path / "answers.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        concepts = ConceptStore(db)
        row = Concept(label="Example", kind=kind, subject="user", evidence_model="set")
        cid = concepts.add(row)
        ids = [memories.add(kind="fact", content=text, embedding=np.eye(3, dtype=np.float32)[i]).id
               for i, text in enumerate(("Original question", "Agreement", "Another report"))]
        concepts.dependencies.add(cid, [[("memory", str(mid)) for mid in ids[:2]]])
        register_answer_sources(concepts, row, [ids[2]])
        db.execute_commit("UPDATE memories SET content=? WHERE id=?", ("Changed", ids[0]))
        assert concepts.dependencies.is_viable(cid) == (kind == "taste")
