"""An activity can recur for many reasons. Only count explicit enjoyment."""
from collections import defaultdict

from app.core.concepts.choice_observations import observation
from app.core.concepts.concept_support import revision_hash
from app.core.concepts.proposers.base import CandidateProposal
from app.core.concepts.pursuit_choices import note_activity
from app.core.infra import timephrase
from app.core.memory.self_taste import taste_terms

_KEY = "concept_synth.enjoyed_choices.aiko"


def groups(notes, declarations):
    """One vote per day from distinct autonomous, executed virtual episodes."""
    cutoffs = {}
    for m in declarations:
        side, obj = taste_terms(m.content)
        if side in {"stop_like", "dislike"}:
            cutoffs[obj] = timephrase.parse_iso(m.created_at)
    seen = set()
    selected = defaultdict(dict)
    for m in notes:
        choice = m.metadata.get("activity_choice")
        if (not isinstance(choice, dict) or choice.get("enjoy_activity") is not True
                or m.metadata.get("superseded_by") or m.metadata.get("superseded_reason")
                or m.tier == "archive" or m.confidence < .4):
            continue
        activity = note_activity(m)
        row = observation(m, activity)
        stamp = timephrase.parse_iso(row.occurred_at) if row else None
        if not stamp or activity in cutoffs and stamp <= cutoffs[activity]:
            continue
        keys = {("run", row.run), ("event", row.event), ("episode", row.episode)}
        if keys & seen:
            continue
        seen.update(keys)
        selected[activity][stamp.date()] = m
    return {activity: list(days.values())[-6:] for activity, days in selected.items()
            if len(days) >= 3}


def review_choices(worker, declarations, stats):
    """Use the existing taste pass and dependency ledger without a new model call."""
    notes = worker._memory_store.iter_by_kinds({"pursuit_note"})[-64:]
    if not notes:
        return
    store = worker._concept_store
    prior = worker._load_sigs(_KEY)
    current = {}
    for activity, support in groups(notes, declarations).items():
        label = "you like " + activity
        # A conflicting explicit preference needs its own review. A virtual
        # activity alone cannot overturn a dislike.
        if any(c.label == "you dislike " + activity
               for c in store.list_by(subject="aiko", kind="taste", status="active")):
            continue
        nodes = [("memory", str(m.id)) for m in support]
        revisions = {node: store.dependencies.fingerprint(node) for node in nodes}
        current[activity] = revision_hash(list(revisions.items()))
        if prior.get(activity) == current[activity]:
            continue
        worker._persist(CandidateProposal(
            label=label, kind="taste", subject="aiko", confidence=.7, evidence=nodes,
            dependency_revisions=revisions,
            rationale="You chose this activity for the enjoyment of doing it on separate days.",
        ), stats)
    if current != prior:
        worker._save_sigs(_KEY, current)
