"""Post-reply counterfactuals for T3. Nothing here renders or earns exposure."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
import time

from app.core.concepts.concept_view import concept_view_from
from app.core.concepts.concept_dedupe import vector_cosine
from app.core.concepts.understanding_arcs import retrospective_request
from app.core.infra import timephrase
from app.core.memory.echo_detector import tokens
from app.core.session.context_budget_selector import ContextCandidate
from app.llm.token_utils import estimate_tokens


RECEIPT_VERSION = 5
# Coarse cosine band in this shadow experiment only. No added embedding pass.
_SEMANTIC_BAND = 0.7
_RESET = re.compile(r"\b(?:actually|correction|i meant|instead|different (?:topic|story)|"
                    r"changing (?:the )?subject|anyway|new question|no longer|"
                    r"(?:that|which) reminds me|speaking of|by the way)\b", re.I)
_REFERENCE = re.compile(r"\b(?:that|it|those|this part|the same|that one|what i meant)\b", re.I)
_BARE = re.compile(
    r"(?:why (?:that|this)(?: one)?|(?:tell me|say) more(?: about (?:that|it))?|"
    r"(?:that|this)(?:['’]s| was| is) (?:exactly )?(?:what i meant|the (?:bit|part) "
    r"i (?:meant|was proud of|liked|loved|was worried about)))[.!? ]*", re.I)
_QUALIFIER = re.compile(r"\b(?:unless|except|only when|only if|no longer|rather than)\b", re.I)
_INDEPENDENCE = re.compile(r"\b(?:independen\w*|without (?:any )?(?:help|assistance)|"
                           r"by (?:my|your|him|her)self|on (?:my|your|his|her|their) own)\b", re.I)


def _anchors(text):
    words = tokens(text)
    if _INDEPENDENCE.search(text):
        words.add("independence")
    return words


def _focus(text):
    """Use a substantive closing question or new sentence as the lexical probe."""
    if _BARE.fullmatch(text.strip()):
        return set(), False
    tail = re.split(r"(?<=[.!?])\s+", text.strip())[-1]
    if tail != text.strip() and len(tail.split()) >= 3 and not _BARE.fullmatch(tail):
        last = _anchors(tail)
        if len(last) >= (3 if _REFERENCE.search(tail) else 2):
            return last, True
    return _anchors(text), False


def _aged_label(concept):
    if not timephrase.has_relative_deictic(concept.label):
        return False
    stamp = timephrase.parse_iso(getattr(concept, "created_at", None))
    return stamp is not None and (timephrase.utcnow() - stamp).days >= 1


@dataclass
class ShadowPool:
    session: str
    owner: str
    candidates: list
    chosen: list
    visible: set
    memory_ids: set
    blocked: set
    scope_states: dict
    contexts: set
    seeds: list
    seed_candidates: list
    hot: list
    neighbors: list
    activation_limit: int
    minimum: float
    embedding: object = None
    memory_text: str = ""
    group_candidates: tuple = ()
    group_user_name: str = ""
    group_spare: int = 0
    group_slot: bool = False
    group_minimum: float = 0.0


def _roots(edges):
    return {("memory" if e.src_type == "moment" else e.src_type, str(e.src_id))
            for e in edges if e.polarity > 0}


def _select(pool, chosen, budget, terms, evidence, memory_ids, scopes, visible, memory_terms=(), *,
            primed=(), carry=(), similarity=None, bare=False, focused=False, opening=()):
    """Keep the live flex slot/token envelope; compare marginal benefit after each pick."""
    picked = []
    reasons = {}
    covered = {("memory", str(mid)) for mid in memory_ids}
    covered_words = set(memory_terms) & terms
    protected = {c.payload.concept_id for c in chosen if c.payload.kind == "boundary"}

    def claim(candidate):
        row = candidate.payload
        # The same words can have different implicit scopes. Keep those distinct.
        if row.concept_id in scopes or row.kind == "boundary" or not row.label.strip():
            return row.concept_id
        return row.user_id, row.subject, row.kind, row.status, row.label.strip()

    stated = set()
    for candidate in pool:
        if candidate.pinned and candidate.payload.concept_id in visible:
            covered.update(_roots(evidence.get(candidate.payload.concept_id, ())))
            stated.add(claim(candidate))
            covered_words.update(_anchors(candidate.payload.label) & terms)
    remaining = {c.payload.concept_id: (c, _roots(evidence.get(c.payload.concept_id, ())),
                                       terms & _anchors(c.payload.label),
                                       bool(_QUALIFIER.search(c.payload.label)))
                 for c in pool if not c.pinned}
    reserved = sum(c.tokens for c in chosen if c.payload.concept_id in protected)
    carry_order = {cid: -index for index, cid in enumerate(carry)}
    # Compare like with like. Legacy concepts can lack a usable label vector.
    use_vectors = similarity and all(similarity.get(cid) is not None for cid in remaining)
    semantic_id = None
    if use_vectors and not bare and not focused:
        scores = sorted(((similarity[cid], cid) for cid in remaining), reverse=True)
        if scores:
            best, ident = scores[0]
            if best >= _SEMANTIC_BAND or (len(scores) > 1 and best >= .6
                                         and round(best - scores[1][0], 1) >= .2):
                semantic_id = ident
    while remaining and len(picked) < len(chosen):
        ranked = []
        for cid, (candidate, roots, anchors, qualified) in remaining.items():
            if candidate.tokens > budget or claim(candidate) in stated:
                continue
            if cid not in protected and (candidate.tokens > budget - reserved
                                         or len(chosen) - len(picked) <= len(protected)):
                continue
            matched = scopes.get(cid) == "matched"
            qualifier = bool(anchors and qualified)
            special = cid in protected or matched or qualifier
            # Being the best of a weak pool does not establish a useful callback.
            # A whole-turn vector can describe the earlier subject of a pivot.
            if not (special or anchors or cid in carry or cid == semantic_id):
                continue
            if (not special and roots and roots <= covered and not anchors - covered_words
                    and cid not in carry):
                continue
            reason = ("boundary" if cid in protected else "scope" if matched else
                      "qualification" if qualifier else
                      "new_detail" if anchors - covered_words else "follow_up" if cid in carry
                      else "graph" if cid in primed else "semantic" if not anchors
                      else "relevance")
            # A bare continuation is the one place an unchanged previous pick can
            # win without a repeated topic word. Break close ties by stable ID.
            # Reserve room for boundaries; their membership doesn't establish the subject.
            lead = ()
            if not picked:
                # A verified scope still needs a link to this turn. A broad
                # label can win on cosine simply by spelling out more of it.
                applies = matched and (bool(anchors) or bool(
                    opening and opening & _anchors(candidate.payload.label)))
                lead = (applies, bool(anchors),
                        similarity[cid] if use_vectors else 0, len(anchors))
            continuity = (bare and cid in carry, carry_order.get(cid, 0) if bare else 0)
            rank = (continuity, lead, special, len(anchors - covered_words),
                    cid in carry, cid in primed, candidate.relevance, -cid)
            ranked.append((rank, candidate, roots, anchors, reason))
        if not ranked:
            break
        _, best, roots, anchors, reason = max(ranked, key=lambda row: row[0])
        cid = best.payload.concept_id
        picked.append(cid)
        stated.add(claim(best))
        reasons[cid] = reason
        covered.update(roots)
        covered_words.update(anchors)
        budget -= best.tokens
        if cid in protected:
            protected.remove(cid)
            reserved -= best.tokens
        del remaining[cid]
    return picked, reasons


def _graph_seeds(sample, terms, memory_terms, ranked, by_id, evidence, affinity):
    """Spend a second walk only on a topical seed with a new reachable cluster."""
    seeds = list(sample.seeds)
    if not seeds or sample.activation_limit <= 0 or not any(
        not c.pinned and c.payload.kind != "boundary" and c.tokens > 0 for c in sample.chosen
    ):
        return seeds, "no_search_capacity"
    covered = set(memory_terms)
    for cid in set(ranked) | sample.visible:
        if cid in by_id:
            covered.update(_anchors(by_id[cid].payload.label))
    hot = set(map(str, sample.hot))
    reached = hot.copy()
    live = [c for c in sample.seed_candidates if c.concept_id in seeds]

    def clusters(c):
        return {key for kind, key in _roots(evidence.get(c.concept_id, ())) if kind == "cluster"}

    for c in live:
        covered.update(_anchors(c.label))
        reached.update(clusters(c))
    missing = terms - covered
    if not missing:
        return seeds, "no_uncovered_detail"
    # A side detail can have its own cluster and still take us away from the turn.
    lead = affinity(by_id[ranked[0]].payload) if ranked else None
    alternatives = [c for c in sample.seed_candidates if c.concept_id not in seeds
                    and not _aged_label(c)
                    and missing & _anchors(c.label) and clusters(c) - reached]
    if not alternatives:
        return seeds, "no_better_linked_seed"
    if lead is not None:
        alternatives = [c for c in alternatives if (score := affinity(c)) is not None
                        and score >= lead]
        if not alternatives:
            return seeds, "weaker_topic_match"

    def seed_key(c):
        return (-len(terms & _anchors(c.label)), -len(clusters(c) & hot),
                -(affinity(c) or 0.), c.concept_id)

    proposed = [c.concept_id for c in sorted(live + alternatives, key=seed_key)[:len(seeds)]]
    if len(proposed) == len(seeds) and set(proposed) != set(seeds):
        return proposed, "uncovered_seed_detail"
    return seeds, "no_better_linked_seed"


def compare(host, sample, text, previous):
    view = concept_view_from(host)
    terms, focused = _focus(text)
    pool = list(sample.candidates)
    by_id = {c.payload.concept_id: c for c in pool}
    evidence = view.selection_evidence(set(by_id) | {c.concept_id for c in sample.seed_candidates})
    chosen = [c for c in sample.chosen if not c.pinned]
    budget = sum(c.tokens for c in chosen)
    boundaries = {c.payload.concept_id for c in chosen if c.payload.kind == "boundary"}
    candidates = [c for c in pool if c.pinned or c.payload.concept_id in boundaries
                  or c.relevance >= sample.minimum and not _aged_label(c.payload)]
    similarities = {}

    def affinity(c):
        if c.concept_id not in similarities:
            score = vector_cosine(sample.embedding, c.embedding)
            similarities[c.concept_id] = round(score, 1) if score is not None else None
        return similarities[c.concept_id]

    for candidate in candidates:
        affinity(candidate.payload)
    memory_terms = _anchors(sample.memory_text)
    args = (chosen, budget, terms, evidence, sample.memory_ids, sample.scope_states,
            sample.visible, memory_terms)
    bare = bool(_BARE.fullmatch(text.strip()))
    # A short opening can declare the context for the question that follows.
    # Do not revive a longer story or a context left behind on a pivot.
    opening = set()
    if focused and sample.scope_states and not _RESET.search(text):
        parts = re.split(r"(?<=[.!?])\s+", text.strip())
        if len(parts) == 2 and len(parts[0].split()) <= 5 and re.match(
                r"^I(?:['’]m| am) ", parts[0], re.I):
            opening = _anchors(parts[0])
    options = dict(similarity=similarities, bare=bare, focused=focused, opening=opening)
    ranked, rank_why = _select(candidates, *args, **options)
    if bare:
        seeds, walk_reason = sample.seeds, "continuation"
    else:
        seeds, walk_reason = _graph_seeds(sample, terms, memory_terms, ranked, by_id,
                                          evidence, affinity)
    neighbors = list(sample.neighbors)
    expanded = walk_reason == "uncovered_seed_detail"
    if expanded:
        pinned_ids = {c.payload.concept_id for c in pool if c.pinned}
        exclude = pinned_ids | set(sample.seeds) | set(seeds)
        neighbors = [c.concept_id for c, _ in view.activated(
            sample.hot, seed_concept_ids=seeds, limit=sample.activation_limit)
            if c.concept_id not in exclude]
    previous = previous or {}
    compat = bool(previous and not _RESET.search(text) and (bare or _REFERENCE.search(text))
                  and len(text.split()) <= 14
                  and not (sample.contexts and previous.get("contexts")
                           and sample.contexts.isdisjoint(previous["contexts"])))
    # A specific new subject on a short turn takes precedence over a pronoun.
    topical = {c.payload.concept_id for c in pool if not c.pinned
               and c.payload.kind != "boundary" and terms & _anchors(c.payload.label)}
    if (topical.isdisjoint(previous.get("combined", ())) and
            (topical or not bare)):
        compat = False
    prior = list(previous.get("combined", ())) if compat else []
    extra_ids = (set(neighbors) | set(prior)) - by_id.keys() - sample.blocked
    if retrospective_request(text):
        # Only the normal pool has its optional retrospective arc costed.
        extra_ids.clear()
    extras = []
    for cid in sorted(extra_ids):
        concept = view.selection_extra(cid, sample.owner)
        if concept is not None and not _aged_label(concept):
            extras.append(ContextCandidate("concept", sample.minimum,
                          estimate_tokens(concept.label) + 16, 3000, concept, key=f"k{cid}"))
    if extras:
        # Do not bring back a child suppressed by a generalization. A newly
        # discovered parent is evaluated as a discovery until normal admission.
        extras = [c for c in extras if c.payload.kind != "generalization"]
        allowed = {c.payload.concept_id for c in host._suppress_generalized_children(pool + extras)}
        extras = [c for c in extras if c.payload.concept_id in allowed]
        evidence.update(view.selection_evidence(c.payload.concept_id for c in extras))
    by_id.update((c.payload.concept_id, c) for c in extras)
    for c in extras:
        affinity(c.payload)
    revisions = {}

    def revision(cid):
        if cid not in revisions:
            revisions[cid] = view.selection_revision(by_id[cid].payload, evidence.get(cid, ()))
        return revisions[cid]

    carry = [cid for cid in prior if cid in by_id and not _aged_label(by_id[cid].payload)
             and (bare or cid in topical)
             and sample.scope_states.get(cid, "matched") == "matched" and revision(cid)
             and previous.get("revisions", {}).get(str(cid)) == revision(cid)]
    primed = set(neighbors) - set(sample.neighbors)
    seeded_pool = [c for c in candidates if not expanded or c.order < 2000
                   or c.payload.concept_id in neighbors or c.payload.concept_id in boundaries]
    seeded_pool += [c for c in extras if c.payload.concept_id in primed]
    seeded, seed_why = (_select(seeded_pool, *args, primed=primed, **options)
                        if expanded else (ranked, rank_why))
    combined, why = seeded, seed_why
    if carry:
        seeded_ids = {c.payload.concept_id for c in seeded_pool}
        combined, why = _select(seeded_pool + [by_id[i] for i in carry if i not in seeded_ids],
                                *args, primed=primed, carry=carry, **options)
    live = [c.payload.concept_id for c in chosen]
    review_ids = set(live + ranked + seeded + combined)
    prefixes = {}
    if "combined" in previous:
        for name, ids in (("live", live), ("combined", combined)):
            count = 0
            for old, new in zip(previous[name], ids, strict=False):
                if old != new:
                    break
                count += 1
            prefixes[name] = count
    return {
        "version": RECEIPT_VERSION, "owner": sample.owner, "live": live,
        "focused_tail": focused,
        "selection_outcome": ("no_slots" if not chosen else "empty" if not combined else
                              "boundaries_only" if set(combined) <= boundaries else "topical"),
        "visible": sorted(sample.visible),
        "ranked": ranked, "seeded": seeded, "combined": combined,
        "reasons": [rank_why, seed_why, why], "pool_size": len(pool),
        "seed_candidates": len(sample.seed_candidates),
        "live_seeds": sample.seeds, "shadow_seeds": seeds, "extra_walk": expanded,
        "walk_reason": walk_reason,
        "live_neighbors": sample.neighbors, "shadow_neighbors": neighbors,
        "eligible_carry": carry, "follow_up": compat, "contexts": sorted(sample.contexts),
        "carry_examined": prior, "unadmitted_neighbors": sorted(set(neighbors) - set(by_id)),
        "common_leading_flex_ids": prefixes,
        "budget": budget, "estimated_tokens": sum(by_id[i].tokens for i in combined),
        "revisions": {cid: revision(cid) for cid in combined},
        "labels": {cid: by_id[cid].payload.label[:220] for cid in review_ids},
    }


def record_completed(host, telemetry, user_id, assistant_id, text):
    if not user_id or not assistant_id:
        return
    sample = getattr(telemetry, "concept_shadow", None)
    if sample is not None and (not isinstance(sample, ShadowPool)
                               or sample.session != host.session_key):
        return
    db = host._chat_db
    session = host.session_key
    current = db.get_message_row(assistant_id)
    user = db.get_message_row(user_id)
    if (not current or current.role != "assistant" or current.session_id != session
            or not user or user.role != "user" or user.session_id != session
            or user.id >= current.id):
        return
    if sample is None:
        status = (getattr(telemetry, "concepts_surfaced", {}) or {}).get("reason") or "no_pool"
        _save(db, assistant_id, user_id, {"version": RECEIPT_VERSION, "skipped": status})
        return
    prev = db.get_messages_before(session, before_id=user_id, limit=1)
    previous = None
    before = timephrase.parse_iso(prev[0].created_at) if prev else None
    now = timephrase.parse_iso(user.created_at)
    if (before and now and prev[0].role == "assistant"
            and 0 <= (now - before).total_seconds() <= 900):
        entry = db.execute_fetchone("SELECT receipt FROM concept_selection_shadow "
                                    "WHERE assistant_id = ?", (prev[0].id,))
        if entry:
            previous = json.loads(entry[0])
            if previous.get("owner") != sample.owner or previous.get("version") != RECEIPT_VERSION:
                previous = None
    start = time.perf_counter()
    receipt = compare(host, sample, text, previous)
    receipt["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 2)
    if getattr(getattr(host, "_memory_settings", None), "enabled", False) is True:
        try:
            from app.core.conversation.group_shadow import compare_groups

            receipt["memory_groups"] = compare_groups(
                sample, rag=getattr(host, "_rag_retriever", None),
                store=getattr(host, "_memory_store", None), db=db)
        except Exception:
            # A diagnostic failure must not discard the concept comparison.
            receipt["memory_groups"] = {"version": 1, "status": "error"}
    receipt["practical_reply_kind"] = getattr(telemetry, "practical_reply_kind", "")
    receipt["live_prefix_changed_by_tier"] = getattr(telemetry, "prefix_changed_by_tier", {})
    _save(db, assistant_id, user_id, receipt)


def _save(db, assistant_id, user_id, receipt):
    conn = db._get_conn()
    with conn:
        conn.execute("INSERT OR IGNORE INTO concept_selection_shadow VALUES (?, ?, ?)",
                     (assistant_id, user_id, json.dumps(receipt)))
        conn.execute("DELETE FROM concept_selection_shadow WHERE assistant_id <= "
                     "(SELECT assistant_id FROM concept_selection_shadow "
                     "ORDER BY assistant_id DESC LIMIT 1 OFFSET 512)")
