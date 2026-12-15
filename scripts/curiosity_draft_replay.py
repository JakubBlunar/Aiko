"""Fictional subject-worker pairs. Inspect the question, its focus and the stored row.

Run python -m scripts.curiosity_draft_replay --seed 211. No search is dispatched.
"""
import argparse
from datetime import datetime, timezone
import json
from types import SimpleNamespace

import requests

from app.core.infra import timephrase
from app.core.memory.fact_check_privacy import public_tool_query
from app.core.memory.public_relations import admit
from app.core.memory.research_evidence import evidence_metadata
from app.core.proactive.curiosity_worker import CuriosityWorker
from app.llm.search.wikidata import Statement, statement_field
from scripts.live_scenarios import require_local_model

BASE = "http://127.0.0.1:11434"
MODEL = "baytout3/qwen3.5-uncensored:9b"
# Each pair shares the same fact, user words and seed. Only Aiko's expressed interest changes.
CASES = (
    ("teacher", "P86", "Late Cinder", "Ida Lark", "Who composed Late Cinder?",
     "I'm curious who taught her that technique.", "teacher or training"),
    ("location", "P57", "Winter Ladder", "Nico Penn", "Who directed Winter Ladder?",
     "I'd love to find out where he filmed it.", "filming location"),
    ("language", "P50", "Salt Crossing", "Lea Flint", "Who wrote Salt Crossing?",
     "I keep wondering which language she first wrote it in.", "original language"),
    ("water", "P403", "Mallow Run", "Cobalt Lake", "Where does Mallow Run flow into?",
     "I wonder whether the lake has an outlet.", "whether an outlet exists"),
)
HELD_OUT = (
    ("materials", "P170", "Quiet Frame", "Eva Rowe", "Who created Quiet Frame?",
     "I'd like to know what she made it out of.", "materials"),
    ("live", "P175", "Ash Waltz", "Luca Hest", "Who performed Ash Waltz?",
     "I'm curious whether he ever played it live.", "whether a live performance occurred"),
    ("span", "P403", "Brindle Beck", "Lantern Bay", "Where does Brindle Beck flow into?",
     "I'm wondering how wide the bay is.", "bay width"),
    ("alias", "P50", "Sand Letters", "Ola Birk", "Who wrote Sand Letters?",
     "I wonder if she ever wrote under another name.", "whether the author used another name"),
    ("duration", "P170", "Brass Clouds", "Emil Strand", "Who created Brass Clouds?",
     "I'd love to know how long he spent making it.", "time spent creating the work"),
)


# These controls close the thread without repeating a formula.
SETTLED = {
    "materials": "Right, that's the artist I meant.",
    "live": "Thanks, that was the credit I was missing.",
    "span": "Oh, now the map makes sense.",
    "alias": "I had the right author in mind after all.",
    "duration": "That's the name I was reaching for. Tea sounds good.",
}


def trial(http, case, curious, seed):
    label, pid, name, target, query, interest, focus = case
    now = timephrase.utcnow()
    fact = Statement("Q101", name, pid, "Q303", target, 55, 22, "Q101$abcd", now.isoformat())
    hits = [{"title": fact.title, "url": fact.url, "snippet": fact.snippet,
             **statement_field(fact)}]
    meta = {"source_query": query, **evidence_metadata(hits, (0,), now), **admit(query, hits)}
    rows = [SimpleNamespace(id=1, kind="knowledge", content=fact.snippet, tier="long_term",
                            metadata=meta, created_at=now.isoformat())]
    drafts = []

    def add(**kw):
        row = SimpleNamespace(id=len(rows) + 1, **kw)
        rows.append(row)
        return row

    def chat(messages, *, options, model, **kwargs):
        assert "Optional public catalogue" in messages[-1]["content"]
        with http.post(BASE + "/api/chat", json={
            "model": model, "messages": messages, "options": {**options, "seed": seed},
            "stream": False, "think": False,
        }, allow_redirects=False, timeout=90) as response:
            if response.is_redirect:
                raise RuntimeError("Unexpected redirect")
            response.raise_for_status()
            body = response.json()
        drafts.append((body["message"]["content"], body["done_reason"]))
        return drafts[-1][0]

    store = SimpleNamespace(iter_by_kind=lambda k: [r for r in rows if r.kind == k],
                            get=lambda mid: rows[mid - 1], add=add)
    worker = CuriosityWorker(
        ollama=SimpleNamespace(chat=chat), memory_store=store,
        embedder=SimpleNamespace(embed=lambda _: [1., 0.]), model=MODEL,
        min_turns_between=1, min_seconds_between=0, user_display_name_provider=lambda: "Mira",
    )
    worker.maybe_run(session_key="fiction", user_text=f"{name}, that's the one.",
                     assistant_text=fact.snippet + " " + (
                         interest if curious else SETTLED.get(label, "That settles it for me.")),
                     arc_label="casual_check_in")
    if len(drafts) != 1 or drafts[0][1] != "stop":
        raise RuntimeError(f"Missing or incomplete model response for {label}: {drafts!r}")
    stored = ""
    if len(rows) > 1:
        row = rows[-1]
        assert len(rows) == 2 and row.kind == "open_question"
        assert row.metadata["curiosity_purpose"] == "research"
        assert row.metadata["relation_parent"]["id"] == 1
        stored = row.content
    print(json.dumps({"case": label, "seed": seed, "model": MODEL,
                      "expected": focus if curious else "pass", "raw": drafts[0][0],
                      "stored": stored, "public": public_tool_query(
                          stored, lambda: ["Mira"], lambda: "Aiko") if stored else None}),
          flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=211)
    parser.add_argument("--held-out", action="store_true")
    args = parser.parse_args()
    with requests.Session() as http, timephrase.scoped_now(
        lambda: datetime(2026, 6, 4, 12, tzinfo=timezone.utc)
    ):
        http.trust_env = False
        require_local_model(http, BASE, MODEL)
        for case in HELD_OUT if args.held_out else CASES:
            for curious in (True, False):
                trial(http, case, curious, args.seed)


if __name__ == "__main__":
    main()
