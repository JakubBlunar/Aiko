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
    result = {"version": 1}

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
    anchor = max(direct, key=lambda c: c.relevance).payload.record
    mid = int(anchor.id)
    current = store.get(mid)
    if current is None or current.content != anchor.content:
        return finish("anchor_changed")
    view = groups_for(mid, owner=sample.owner, store=store, db=db)
    if view.partial:
        return finish("incomplete")
    if not view.groups:
        return finish("no_link")
    result.update(anchor=mid, kinds=[g.kind for g in view.groups])
    visible = sample.memory_ids
    seen = set()
    for ident in visible:
        if row := store.get(ident):
            seen.update(source_ids(row))
    options = []
    for group in view.groups:
        for member in (group.root, *group.updates):
            if member.memory_id in visible:
                continue
            row = store.get(member.memory_id)
            if row is None or reference_revision(row) != member.revision:
                return finish("source_changed")
            if seen.intersection(source_ids(row)):
                continue
            score = vector_cosine(sample.embedding, row.embedding)
            if score is not None and math.isfinite(score):
                options.append((min(1.0, float(score)), member))
    if not options:
        return finish("already_visible_or_unscored")
    # Prefer the best match to the question, breaking ties by report order.
    score, member = max(options, key=lambda pair: (pair[0], pair[1].message_id))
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
                  similarity=round(score, 3), spare_tokens=sample.group_spare)
    if sample.group_slot and len(siblings) < cap and cost <= sample.group_spare:
        return finish("would_add")
    for candidate in sorted(siblings, key=lambda c: c.relevance):
        if (candidate.relevance >= score or candidate.pinned
                or candidate.payload.memory_pinned or candidate.tokens + sample.group_spare < cost):
            continue
        old_id = int(candidate.payload.record.id)
        old = store.get(old_id)
        if old is not None and not old.pinned:
            return finish("would_replace", displaced=old_id, released_tokens=candidate.tokens)
    return finish("keep_selection")
