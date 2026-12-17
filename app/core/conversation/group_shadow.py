"""Post-reply comparison of one typed neighbor with the existing sibling budget."""
import math
import time

from app.core.concepts.concept_dedupe import vector_cosine
from app.core.memory.memory_relations import reference_revision
from app.core.memory.recall_records import source_ids
from app.core.memory.typed_groups import groups_for
from app.core.rag.recall_semantics import recall_cost
from app.llm.token_utils import estimate_tokens


def compare_groups(sample, *, rag, store, db):
    """No retrieval, exposure credit, prompt insertion or new text in the receipt."""
    start = time.perf_counter()
    result = {"version": 2}

    def finish(status, **extra):
        return dict(result, status=status, **extra,
                    elapsed_ms=round((time.perf_counter() - start) * 1000, 3))

    if not sample.group_candidates:
        return finish("no_visible_memory")
    if (not getattr(rag, "_topic_expansion_enabled", False) or store is None
            or not sample.owner or not sample.session.startswith(sample.owner + ":")):
        return finish("unavailable")
    direct, siblings = [], []
    digest = False
    for candidate in sample.group_candidates:
        hit = candidate.payload
        if hit.record.kind == "topic_digest":
            digest = True
        elif hit.expansion:
            siblings.append(candidate)
        elif candidate.relevance >= rag._expand_trigger_score:
            direct.append(candidate)
    cap = rag._digest_sibling_cap if digest else rag._expand_max
    if not direct or cap <= 0 or sample.embedding is None:
        return finish("no_anchor_or_budget")
    # Only try a second strong, already visible anchor if the first
    # offers no complete group. Never walk from a proposed sibling.
    checks = []
    result.update(anchor_checks=checks, live_direct=len(direct), live_siblings=len(siblings),
                  sibling_cap=cap, with_digest=digest)
    for candidate in sorted(direct, key=lambda c: -c.relevance)[:2]:
        anchor = candidate.payload.record
        mid = int(anchor.id)
        current = store.get(mid)
        if current is None or current.content != anchor.content:
            checks.append("anchor_changed")
            continue
        view = groups_for(mid, owner=sample.owner, store=store, db=db)
        if view.partial:
            checks.append("incomplete")
        elif not view.groups:
            checks.append("no_link")
        else:
            checks.append("linked")
            break
    else:
        return finish(checks[0])
    result.update(anchor=mid, kinds=[g.kind for g in view.groups])
    visible = sample.memory_ids
    seen = set()
    for ident in visible:
        if row := store.get(ident):
            seen.update(source_ids(row))
    options = []
    covered = set()
    same_source = set()
    for group in view.groups:
        for member in (group.root, *group.updates):
            if member.memory_id in visible:
                if member.memory_id != mid:
                    covered.add(member.memory_id)
                continue
            row = store.get(member.memory_id)
            if row is None or reference_revision(row) != member.revision:
                return finish("source_changed")
            if seen.intersection(source_ids(row)):
                same_source.add(member.memory_id)
                continue
            score = vector_cosine(sample.embedding, row.embedding)
            if score is not None and math.isfinite(score):
                options.append((min(1.0, float(score)), member, group.kind))
    result.update(live_linked=len(covered), same_source=len(same_source),
                  alternatives=len(options))
    if not options:
        return finish("already_visible_or_unscored")
    # Prefer the best match to the question, breaking ties by report order.
    score, member, kind = max(options, key=lambda pair: (pair[0], pair[1].message_id))
    result.update(candidate_kind=kind, similarity=round(score, 3))
    if score < max(rag._expand_min_sim, sample.group_minimum):
        return finish("low_similarity")
    row = store.get(member.memory_id)
    if row is None or reference_revision(row) != member.revision:
        return finish("source_changed")
    hit = rag._memory_to_hit(row, score=score, expansion=True)
    cost = recall_cost(rag, hit, sample.group_user_name, estimate_tokens)
    if not cost:
        return finish("unrenderable")
    result.update(candidate=member.memory_id, role=member.role, tokens=cost,
                  spare_tokens=sample.group_spare)
    if sample.group_slot and len(siblings) < cap and cost <= sample.group_spare:
        return finish("would_add", token_delta=cost, linked_delta=1)
    for candidate in sorted(siblings, key=lambda c: c.relevance):
        if (candidate.relevance >= score or candidate.pinned
                or candidate.payload.memory_pinned or candidate.tokens + sample.group_spare < cost):
            continue
        old_id = int(candidate.payload.record.id)
        old = store.get(old_id)
        if old is not None and not old.pinned:
            return finish("would_replace", displaced=old_id, released_tokens=candidate.tokens,
                          displaced_similarity=round(candidate.relevance, 3),
                          token_delta=cost - candidate.tokens,
                          linked_delta=int(old_id not in covered))
    return finish("keep_selection")
