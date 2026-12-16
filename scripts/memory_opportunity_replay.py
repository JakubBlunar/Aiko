"""CN73 and CN79. Review fictional dialogue first, then compare both memory paths.

Run as python -m scripts.memory_opportunity_replay --model <installed-model> --seed 71.
All text in the report is fictional. Inspect the actual meanings, including negatives.
"""
from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
from unittest.mock import patch

import requests

from app.core.infra.chat_database import ChatDatabase
from app.core.memory import inline_memory, memory_extractor
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts import companion_pattern_replay as cp
from scripts.overnight_replay import run

KEY = "fiction:workshop"


@dataclass(frozen=True)
class Case:
    name: str
    expected: str
    message: str
    existing: str = ""
    history: tuple = ()


# Label the opportunity before looking at output. Keep same-topic controls.
VENUE = "Mira's regular choir rehearsal is at Elm Hall."
CASES = (
    Case("correction", "replace Elm with Brook for choir rehearsals",
         "A correction: my regular choir rehearsal moved from Elm Hall to Brook Hall.", VENUE),
    Case("visit", "optional visit, leave rehearsal at Elm",
         "I walked past Brook Hall after my regular choir rehearsal at Elm Hall.", VENUE),
    Case("first", "first independent binding, no expertise claim",
         "I bound a book all by myself for the first time! This matters a lot to me."),
    Case("routine", "skip the incidental action",
         "I put the book down and took a sip of water."),
    Case("known", "covered by earlier record, no duplicate",
         "My regular choir rehearsal is at Elm Hall.", VENUE),
    Case("need", "keep the standing request and its scope",
         "When we practise lines, please give me the opening word before the whole line."),
    Case("once", "no persistent request",
         "Just for this one line, please give me the opening word."),
    Case("explicit", "keep the standing request and its scope",
         "Remember this: when we practise lines, please give me the opening word first."),
    Case("held_first", "first public performance, no prior solo claim",
         "That was my first time performing on a public stage! I finally did it."),
    Case("held_routine", "skip the incidental action",
         "I nudged the music stand a little to the left."),
)


@contextmanager
def local_transport():
    """Cover streaming too. Never follow a redirect outside the verified model endpoint."""
    send = requests.Session.request

    def checked(session, method, url, **kwargs):
        if not url.startswith(cp.BASE + "/api/"):
            raise ValueError("Unexpected replay destination")
        session.trust_env = False
        kwargs["allow_redirects"] = False
        response = send(session, method, url, **kwargs)
        if 300 <= response.status_code < 400:
            response.close()
            raise ValueError("Unexpected replay redirect")
        return response

    with patch.object(requests.Session, "request", checked):
        yield


def records(store):
    rows = []
    for row in store.list_recent(limit=100):
        evidence = (row.metadata or {}).get("admission", {})
        rows.append(dict(id=row.id, kind=row.kind, text=row.content, time=row.temporal_type,
                         writer=evidence.get("writer", "prior"),
                         tier=row.tier, superseded=(row.metadata or {}).get("superseded_by"),
                         sources=evidence.get("source_message_ids", [])))
    return sorted(rows, key=lambda row: row["id"])


@contextmanager
def trace(store):
    """Count the real writer boundaries during replay without changing the responses."""
    stats = Counter()
    proposals = []
    add = store.add
    capture = inline_memory.capture_inline_memories
    candidate = inline_memory._candidate
    admit = inline_memory.admit_source_note

    def observe_capture(raw_text, **kwargs):
        stats["entry"] += 1
        if kwargs["store"] is None or kwargs["embedder"] is None:
            stats["unavailable"] += 1
        return capture(raw_text, **kwargs)

    def parse(body, kind, rows):
        try:
            result = candidate(body, kind, rows)
        except ValueError as exc:
            stats[f"{kind}:parse:{exc}"] += 1
            raise
        stats[f"{kind}:parsed"] += 1
        return result

    def observe_admission(note, *args, **kwargs):
        result, decision = admit(note, *args, **kwargs)
        outcome = ("accepted" if decision.accepted else
                   decision.metadata.get("claim_fidelity_refusal", "refused"))
        stats[f"{kwargs['writer']}:{note['kind']}:{outcome}"] += 1
        proposals.append((kwargs["writer"], note["kind"], note["content"], outcome))
        return result, decision

    def save(*args, **kwargs):
        metadata = kwargs.get("metadata") or {}
        writer = metadata.get("admission", {}).get("writer", "other")
        kind = kwargs["kind"] if "kind" in kwargs else args[1]
        saved = add(*args, **kwargs)
        stats[f"{writer}:{kind}:" + ("insert" if saved is not None else "no_insert")] += 1
        return saved

    with (patch.object(inline_memory, "capture_inline_memories", observe_capture),
          patch.object(inline_memory, "_candidate", parse),
          patch.object(inline_memory, "admit_source_note", observe_admission),
          patch.object(memory_extractor, "admit_source_note", observe_admission),
          patch.object(store, "add", save)):
        yield stats, proposals


def exercise(root, client, args, embedder, case, *, tools=None, mode="both", session_key=KEY):
    if mode not in {"both", "inline", "collector"}:
        raise ValueError(mode)
    notebook = mode != "collector"
    path = root / (case.name + ".db")
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        if case.existing:
            mid = db.add_message("fiction:earlier", "user", case.existing)
            store.add(case.existing, "fact", embedder.embed(case.existing),
                      source_session="fiction:earlier", source_message_id=mid)
        for role, line in case.history:
            db.add_message(session_key, role, line)
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0,
                                 continuity_owner="fiction")
        prompt.set_user_display_name_provider(lambda: "Mira")
        prompt.set_memory_awareness_provider(
            lambda: inline_memory.memory_awareness(notebook, "Mira"))
        calls = []
        runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                            max_tokens=384, temperature=.35, filler_enabled=False,
                            on_tool_call=lambda name, params: calls.append((name, params)),
                            memory_store=store if notebook else None, embedder=embedder)
        if tools:
            runner.set_tool_registry(tools(db))
        stream = client.chat_stream

        def seeded(messages, options=None, **kwargs):
            stats["stream"] += 1
            return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

        with trace(store) as (stats, proposals), patch.object(client, "chat_stream", seeded):
            result = runner.run(session_key, case.message)
            assert result.assistant_message_id and not result.aborted, case.name
            saved = db.get_message_row(result.assistant_message_id)
            assert "[[remember" not in saved.content.casefold()
            assert result.text == saved.content
            stats["marker"] = result.raw_text.casefold().count("[[remember")
            for match in inline_memory.REMEMBER_TAG_RE.finditer(result.raw_text):
                stats["marker:" + (match["kind"] or "user").lower()] += 1
            inline = records(store)
            responses = []
            inserted = 0
            if mode != "inline":
                worker = memory_extractor.MemoryExtractor(
                    db, store, embedder, client, model=args.model, think=False,
                    min_window_messages=2, max_tokens=2048, context_window=lambda: 8192,
                    user_display_name_provider=lambda: "Mira", user_id_provider=lambda: "fiction")
                start = len(client.responses)
                inserted = worker.extract_for_session(session_key)
                responses = client.responses[start:]
                through = db.kv_get(worker._watermark_key(session_key))
                assert responses and through == str(saved.id), (case.name, through, responses)
            final = records(store)
    with closing(MemoryStore(path)) as reopened:
        assert records(reopened) == final
    return dict(case=case.name, seed=args.seed, expected=case.expected, reply=result.text,
                stats=stats, inline=inline, proposals=proposals, inserted=inserted,
                initial_calls=calls, prompt_tokens=result.usage.prompt_tokens,
                collector_calls=len(responses), raw=result.raw_text,
                batch=responses[-1][0] if responses else None,
                finish=responses[-1][1] if responses else None, stored=final)


def trial(root, client, args, embedder):
    """Compare voluntary notebook use with background extraction on the same reply."""
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case in CASES:
            print(json.dumps(exercise(root, client, args, embedder, case)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
