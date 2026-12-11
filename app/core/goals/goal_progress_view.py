"""Read a typed, still-supported goal journal entry for conversation."""
from app.core.infra import timephrase
from app.core.memory import promise_lifecycle
from app.core.memory.plan_timing import historical_plan
from app.core.memory.reflective_evidence import current, eligible, revision


LABELS = {"reported_step": "Reported step", "reported_outcome": "Reported outcome",
          "intention": "Intention", "reflection": "Reflection"}
CONCRETE = {"reported_step", "reported_outcome"}


def timely_source(row, now, direction=""):
    if row is None or historical_plan(row, now):
        return False
    if (row.kind == "promise" and
            promise_lifecycle.promise_status(row) in promise_lifecycle.ACTIVE_STATUSES):
        # An unconfirmed promise is a poor clock for what is happening now.
        deadline = promise_lifecycle.promise_deadline(row)
        if deadline:
            return deadline >= now
        from app.core.memory.learned_strategies import words

        return len(words(direction) & words(row.content)) >= 3
    return True


def progress_view(store, family, now):
    """Prefer a reported development, keeping at most one separate personal note."""
    entries = {}
    memory = getattr(store, "_memory_store", None)
    if memory is None:
        return entries
    for goal in family:
        meta = goal.metadata or {}
        for mid in {store.concrete_progress_id(goal), meta.get("last_reflection_id")} - {None}:
            row = memory.get(mid)
            if not row or row.kind != "goal_progress" or not eligible(row):
                continue
            data = row.metadata or {}
            if data.get("goal_id") != goal.id:
                continue
            receipt = data.get("reflective_derivation") or {}
            parent = receipt.get("goal")
            if parent and (parent.get("memory_id") != goal.id
                           or parent.get("revision") != revision(goal)):
                continue
            kind = receipt.get("note_kind", "journal")
            ids = set(receipt.get("cited_memory_ids") or ())
            inputs = [r for r in receipt.get("memory_inputs", []) if r["memory_id"] in ids]
            sources = [memory.get(r["memory_id"]) for r in inputs]
            if (ids != {r["memory_id"] for r in inputs} or (kind in CONCRETE and not ids)
                    or not current({"memory_inputs": inputs}, memory)
                    or any(not timely_source(source, now, goal.content) for source in sources)):
                continue
            slot = "step" if kind in CONCRETE else "thought"
            stamp = timephrase.parse_iso(row.created_at)
            if slot == "step":
                # Rephrasing old evidence in a new reflection never renews an invitation.
                stamps = [timephrase.parse_iso(source.created_at) for source in sources]
                stamp = max((s for s in stamps if s), default=None)
            if stamp and (slot not in entries or stamp > entries[slot][0]):
                entries[slot] = (stamp, LABELS.get(kind, "Journal entry"), row.content)
    return entries
