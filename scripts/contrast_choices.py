"""Replay-only compact selection of directly reported style preferences."""
import json
import re
from dataclasses import replace
from types import SimpleNamespace

from app.core.concepts.concept_applicability import (
    asserted_style_source, reported_preference_receipt, scope_key,
)
from app.core.concepts.concept_support import revision_hash
from app.core.concepts.proposers.communication_style_user import SPEC
from app.core.infra import timephrase


_DIRECT = re.compile(
    r"I (?:now )?(?:prefer|like) (?P<style>[\w-]+ (?:answers|replies|explanations|examples)) "
    r"(?P<context>(?:during|while|when) (?P<activity>[\w-]+(?: (?!instead\b)[\w-]+)?))"
    r"(?P<exception> except during (?P<except>[\w-]+))?(?P<change> instead)?[.!]?"
)
_RULE = """Which new reports should Aiko remember about how to respond?
Select the memory IDs for specific personal communication preferences. Keep valid
exceptions. The same preference stated independently again can add support.
A changed preference replaces only the earlier preference for that activity.
Skip unrelated or unclear statements and references already known. You may pass.
Return JSON only: {"concepts":[{"memory_id":7}]} or {"concepts":[]}.
Use only the memory IDs of the reports you select. The server will copy the
wording and verify all links. Never write a label or explanation."""


def personal_report(memory):
    content = str(getattr(memory, "content", "") or "")
    if asserted_style_source(memory):
        return True
    # The collector can wrap the speaker's *entire* report in attribution.
    # Never strip quotation marks from a message or accept a clipped citation.
    receipt = reported_preference_receipt(memory)
    if not receipt or len(receipt["sources"]) != 1:
        return False
    admission = memory.metadata["admission"]
    name = admission.get("subject_name")
    source = receipt["sources"][0]
    quote = source["quote"]
    return bool(
        admission.get("writer") == "extractor" and isinstance(name, str) and name.strip()
        and content == f"{name} said, “{quote}”"
        and re.match(r"I (?:now )?(?:prefer|like) ", quote)
        and asserted_style_source(SimpleNamespace(content=quote))
        and source["message_id"] == getattr(memory, "source_message_id", None)
        and source.get("session_id") == getattr(memory, "source_session", None)
        and source.get("revision") == revision_hash(["user", quote, source.get("session_id")])
    )


def direct(note):
    receipt = reported_preference_receipt(note)
    if not receipt or len(receipt["sources"]) != 1:
        return None
    source = receipt["sources"][0]
    quote = source["quote"]
    if (source.get("revision") != revision_hash(["user", quote, note.source_session])
            or source["message_id"] != note.source_message_id):
        return None
    return _DIRECT.fullmatch(quote)


def expand(note, match, existing, speaker):
    activity = match["activity"]
    citation = {"memory_id": note.id, "name": activity, "quote": match["context"]}
    exception = match["except"]
    scope = {"contexts": [citation], "exceptions": []}
    if exception:
        scope["exceptions"].append({"name": exception, "memory_id": note.id,
                                    "quote": match["exception"].strip()})
    item = {"label": f"{speaker} said, “{match[0]}”", "confidence": .9,
            "rationale": "Directly stated preference.", "evidence_memory_ids": [note.id],
            "applicability": scope}
    peers = []
    for row in existing:
        old = row.applicability or {}
        if not row.reinforce or old.get("superseded_by"):
            continue
        if any(c["memory_id"] == note.id for c in old.get("contexts", [])):
            return {}
        if scope_key(old)[:2] == ((activity,), (exception,) if exception else ()):
            peers.append(row)
    if match["change"]:
        link = note.metadata.get("contextual_relation") or {}
        targets = [row for row in peers if any(
            c["memory_id"] == link.get("prior_memory_id") for c in row.applicability["contexts"])]
        if len(targets) != 1 or link.get("relation") != "changed_preference":
            return {}
        item.update(supersedes_id=targets[0].id, correction={"memory_id": note.id,
                                                            "quote": match[0]})
    elif peers:
        same = [row for row in peers if re.search(
            r"\b(?:prefer|like) " + re.escape(match["style"]) + r"\b", row.label)]
        if len(same) != 1:
            return {}
        item["reinforces_id"] = same[0].id
    return item


def propose(ctx, **kwargs):
    notes = kwargs["memories"]
    previous = kwargs["existing"]
    choices = {note.id: (note, match) for note in notes if (match := direct(note))}
    if not choices:
        return []

    def choose(system, user):
        rows = [dict(role="user", created_at=note.created_at,
                     content=json.dumps(dict(memory_id=mid, report=match[0])))
                for mid, (note, match) in choices.items()]
        prompt = timephrase.format_transcript(rows)
        prompt += "\nKnown wording:\n" + "\n".join(row.label for row in previous)
        selected = ctx.call_llm(_RULE, prompt)
        ids = [row.get("memory_id") for row in selected if isinstance(row, dict)]
        return [expand(*choices[mid], previous, ctx.user_name)
                for mid in dict.fromkeys(i for i in ids if type(i) is int and i in choices)]

    return SPEC.propose(replace(ctx, call_llm=choose), **kwargs)
