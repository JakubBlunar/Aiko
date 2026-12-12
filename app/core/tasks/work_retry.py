"""Describe when a saved workflow can safely be started again as a new root."""

from app.core.tasks.work_allowance import work_expired
from app.core.tasks.work_outcome import task_outcome


def retry_state(row, children):
    if row.handler_name != "goal_workflow" or row.parent_task_id is not None:
        return None
    outcome = task_outcome(row)["state"]
    if (outcome in {"uncertain", "submitted"} or (row.result or {}).get("outcome") == "submitted"
            or (row.state or {}).get("uncertain_effect")):
        return "possible_write"
    expired_pause = row.status == "paused" and work_expired(row.state)
    if not expired_pause and outcome not in {"partial", "blocked", "failed"}:
        return None
    state = row.state or {}
    if state.get("harness_version") != 1 or not (row.args or {}).get("goal"):
        return None
    by_id = {}
    pending = state.get("pending") or {}
    for step in (state.get("steps") or []) + ([pending] if pending else []):
        if step.get("effect") and step["effect"] != "read":
            return "possible_write"
        if step.get("child_id"):
            by_id[step["child_id"]] = step.get("effect")
    for child in children:
        receipt = (child.result or {}).get("receipt") or {}
        effect = receipt.get("effect") or by_id.get(child.id)
        if (not effect and pending.get("step_id")
                and pending["step_id"] == (child.metadata or {}).get("harness_step_id")):
            effect = pending.get("effect")
        if (effect != "read" or child.state.get("uncertain_effect")
                or child.status in {"running", "paused", "awaiting_input"}):
            return "possible_write"
    return "available"
