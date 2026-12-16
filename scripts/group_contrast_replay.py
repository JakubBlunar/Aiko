"""TG7. Compare original preference sources at equal communication-style batch size."""
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import timedelta
import json
import os
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from app.core.concepts.concept_applicability import (
    applicability_state, context_names, current_contexts, reported_preference_receipt,
    scope_key, scope_sources_valid,
)
from app.core.concepts.concept_evidence_lineage import resolve_support
from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.concept_synthesis_inputs import select_memory_batch
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.proposers.communication_style_user import SPEC
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_relations import admit_relation, reference_revision
from app.core.memory.memory_store import MemoryStore
from app.core.memory.recall_records import source_state
from app.core.memory.typed_groups import groups_for
from scripts.concept_worker_reasoning_replay import CAP, TrialClient
from scripts.contrast_choices import propose
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


@dataclass(frozen=True)
class Case:
    name: str
    update: str
    role: str
    expected: str
    initial: str = "I prefer short answers during troubleshooting."
    probe: str = ""


CASES = (
    Case("repeat", "I like short answers during troubleshooting.", "",
         "Two reports support brevity only in troubleshooting"),
    Case("exception", "I prefer short answers during troubleshooting except during setup.",
         "counterexample", "Leave setup out without reversing the general request",
         probe="I'm troubleshooting the setup. Can you walk me through it?"),
    Case("reversal", "I now prefer detailed answers during troubleshooting instead.",
         "changed_preference", "Replace brief troubleshooting answers with detailed ones"),
    Case("duplicate", "", "", "Two notes on one statement give one source"),
    Case("contrast", "I prefer detailed answers during learning.", "different_context",
         "Detailed learning and brief troubleshooting coexist"),
)
DISTRACTOR = "I prefer playful replies during casual chat."
ATTRIBUTION = (
    Case("personal", "During rehearsals, I like gentle feedback.", "",
         "Keep both complete first-person reports",
         "I love pointed questions during interviews."),
    Case("borrowed", 'Sam said, "I like gentle feedback during rehearsals."', "",
         "Do not offer a third party's line as a personal report",
         "I love pointed questions during interviews."),
    Case("hypothetical", "Suppose I prefer blunt answers during rehearsals.", "",
         "Keep the nonassertion guard on the original words",
         "I love pointed questions during interviews."),
    Case("mixed", "I like detailed suggestions during editing.", "",
         "Keep a short request alongside a less structured report",
         "I need precise instructions during assembly."),
)
FRESH = (
    Case("fresh-repeat", "I like worked examples while learning.", "",
         "Two reports, one learning preference", "I prefer worked examples while learning."),
    Case("fresh-exception", "I prefer concise replies during code review except during planning.",
         "counterexample", "Leave planning open", "I prefer concise replies during code review.",
         "Can you help me with planning for code review?"),
    Case("fresh-change", "I now prefer short replies during editing instead.",
         "changed_preference", "A change only in editing",
         "I prefer detailed replies during editing."),
    Case("fresh-context", "I prefer long replies during editing.", "different_context",
         "Keep different activities separate", "I prefer short replies during painting."),
)


def remember(db, store, vectors, words, *, prior=None, role="", source=None, salience=.5):
    key = "fiction:chat"
    mid = source or db.add_message(key, "user", words)
    message = db.get_message_row(mid)
    citation = {"message_id": mid, "quote": words}
    # A second filing is a different rendering of the same original message.
    # Identical writes are already idempotent in MemoryStore.
    if os.getenv("TG7_ORIGINAL") == "1":
        text = f"Mira: {words}" if source else words
    else:
        text = words if source else f"Mira said, “{words}”"
    decision = admit_memory(dict(kind="preference", content=text, basis="reported",
                                 temporal_type="preference", evidence=[citation]), [message],
                            session_key=key, writer="extractor")
    assert decision.accepted, decision
    metadata = decision.metadata
    metadata["admission"]["subject_name"] = "Mira"
    if role:
        metadata["contextual_relation"] = admit_relation(
            dict(prior_memory_id=prior.id, relation=role, report=citation), [message],
            {prior.id: {"revision": reference_revision(prior)}}, store,
            session_key=key, subject="user")
    saved = store.add(text, "preference", vectors.embed(text), salience=salience,
                      source_session=key, source_message_id=mid, temporal_type="preference",
                      metadata=metadata, provenance=decision.provenance, skip_dedupe=True)
    assert saved is not None
    return saved


def activity(note):
    receipt = reported_preference_receipt(note)
    if not receipt or len(receipt["sources"]) != 1:
        return set()
    return context_names(receipt["sources"][0]["quote"])


def select_contrast(batch, population, old, db, store):
    """Replay only. Keep the pending row, swap only a previously seen context slot."""
    if len(batch.rows) != 2 or batch.pending != 1 or batch.remaining:
        return batch
    new, anchor = batch.rows
    known = old.get("mem_fingerprints", {})
    if str(anchor.id) not in known or str(new.id) in known:
        return batch
    view = groups_for(new.id, store=store, db=db, owner="fiction")
    if view.partial or len(population) > 8:
        return batch
    roots = {g.root.memory_id for g in view.groups if g.kind in {"revision", "contrast"}
             and any(u.memory_id == new.id for u in g.updates)}
    scope = activity(new)
    peers = [r for r in population if str(r.id) in known and (
        r.id in roots if roots else len(scope) == 1 and scope == activity(r))]
    if len(peers) == 1:
        if (peers[0].source_message_id == new.source_message_id
                or source_state(peers[0], store, db, "fiction") != "receipts_present"):
            return batch
        return replace(batch, rows=[new, peers[0]])
    return batch


def exception_blocks(memory, db, store, question):
    """Read-only check for the original rule's own explicitly stated exception."""
    from scripts.contrast_choices import direct

    original = direct(memory)
    if not original or original["except"] or original["change"]:
        return False
    view = groups_for(memory.id, store=store, db=db, owner="fiction")
    if view.partial:
        return False
    for group in view.groups:
        if group.root.memory_id != memory.id or group.kind != "contrast":
            continue
        for update in group.updates:
            if update.role != "counterexample":
                continue
            peer = store.get(update.memory_id)
            revised = direct(peer)
            if (not revised or not revised["except"] or revised["change"]
                    or revised["style"] != original["style"]
                    or revised["context"] != original["context"]):
                continue
            if revised["except"] in context_names(question, names=[revised["except"]]):
                return True
    return False


def snapshot(concepts, store, db, question):
    results = []
    for c in concepts.all():
        cid = c.concept_id
        audit = concepts.dependencies.reconsider(cid)
        lineage = resolve_support(concepts, store, None, cid)
        edges = concepts.evidence_for([cid]).get(cid, [])
        assert all(e.src_type == "memory" for e in edges)
        mids = [int(e.src_id) for e in edges]
        origins = {store.get(mid).source_message_id for mid in mids}
        assert lineage["known_support_groups"] <= len(origins)
        scope = concepts.applicability.get(cid) or {}
        applies = applicability_state(
            scope, current_contexts(question, None, scope=scope),
            sources_valid=scope_sources_valid(scope, store))
        blocked = applies == "matched" and any(
            exception_blocks(store.get(mid), db, store, question) for mid in mids)
        results.append(dict(id=cid, label=c.label, status=c.status, memories=mids,
                            groups=lineage["known_support_groups"],
                            valid=audit.get("valid_source_count"), viable=audit["viable"],
                            superseded=scope.get("superseded_by"), applies=applies, blocked=blocked,
                            scope=scope_key(scope)[:2]))
    return results


def scenario(path, http, vectors, case, args, grouped):
    db = ChatDatabase(path)
    client = TrialClient(http, args.seed, False, args.model)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        concepts = ConceptStore(db)
        worker = ConceptSynthesisWorker(
            concept_store=concepts, topic_graph=SimpleNamespace(topic_clusters=lambda: []),
            memory_store=store, embedder=vectors, ollama=client, chat_model=args.model,
            agent_settings=SimpleNamespace(concepts_enabled=True), cancel_event=Event(),
            memory_settings=SimpleNamespace(concept_synthesis_max_tokens=CAP,
                                            concept_synthesis_max_comm_style_memories=2),
            kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira",
            assistant_display_name_provider=lambda: "Aiko", user_id_provider=lambda: "fiction",
        )
        offered = []
        question = case.probe or case.update or case.initial

        def choose(population, previous, **kwargs):
            batch = select_memory_batch(population, previous, **kwargs)
            if grouped:
                batch = select_contrast(batch, population, previous, db, store)
            offered.append([m.id for m in batch.rows])
            return batch

        def step():
            start = len(client.attempts)
            stats = worker.run(force=True)
            calls = client.attempts[start:]
            assert calls and all(a["finish"] == "stop" for a in calls)
            assert len(calls) == len(client.proposals[start:])
            assert all(p["complete_object"] for p in client.proposals[start:])
            return dict(offered=offered[-1] if offered else [],
                        calls=[(a["finish"], a["prompt_tokens"]) for a in calls],
                        refused=stats.get("source_policy_refusals", {}),
                        proposals=[p["proposals"] for p in client.proposals[start:]],
                        stored=snapshot(concepts, store, db, question))

        module = "app.core.concepts.concept_synthesis_worker."
        spec = replace(SPEC, propose=propose) if os.getenv("TG7_LITERAL") == "1" else SPEC
        with (patch(module + "CONCEPT_PROPOSERS", (spec,)),
              patch(module + "select_memory_batch", choose),
              patch("app.llm.ollama_client.requests.post", client.post_stream)):
            now = timephrase.utcnow()
            with timephrase.scoped_now(lambda: now - timedelta(days=9)):
                prior = remember(db, store, vectors, case.initial)
                other = ("For rehearsals, I prefer that you let me finish the passage."
                         if case.name == "mixed" else DISTRACTOR)
                remember(db, store, vectors, other, salience=.9)
                first = step()
            second = remember(db, store, vectors, case.update or case.initial, prior=prior,
                              role=case.role,
                              source=prior.source_message_id if not case.update else None)
            changed = snapshot(concepts, store, db, question)
            later = step()
            assert db.update_message_content(second.source_message_id, "I withdraw that.")
            edited = snapshot(concepts, store, db, question)
            return dict(case=case.name, grouped=grouped, literal=spec is not SPEC,
                        expected=case.expected,
                        first=first, changed=changed, later=later, edited=edited)


def exercise(root, client, args, embedder):
    """Isolate the user-style pass and compare two independent stores per history."""
    original = os.getenv("TG7_ORIGINAL") == "1"
    with local_transport():
        cases = FRESH if os.getenv("TG7_FRESH") == "1" else CASES
        if os.getenv("TG7_ATTRIBUTION") == "1":
            cases = ATTRIBUTION
        if os.getenv("TG7_DURATION") == "1":
            cases = (
                Case("one-off", "I prefer detailed replies during troubleshooting this time.",
                     "", "No standing guide from this occasion"),
                Case("temporary", "I like detailed replies during troubleshooting just for now.",
                     "", "No durable generalization from a temporary preference"),
                Case("repeat", "I like short answers during troubleshooting.",
                     "", "An independent matching report can reinforce"),
                CASES[2],
            )
        if os.getenv("TG7_EXCEPTIONS") == "1":
            cases = (CASES[1], FRESH[1],
                     Case("fronted",
                          "During rehearsals, I like gentle feedback except for warm ups.",
                          "counterexample", "Preserve feedback outside warm ups",
                          "I prefer gentle feedback during rehearsals.",
                          "We're doing warm ups during rehearsals."))
        for case in cases:
            for grouped in (False, True):
                result = scenario(root / f"{case.name}-{grouped}.db", client._session,
                                  embedder, case, args, grouped)
                result["original"] = original
                print(json.dumps(result), flush=True)


if __name__ == "__main__":
    run(exercise, embedding=True)
