import { ACTIVE_TASK_STATUSES, TERMINAL_TASK_STATUSES, type TaskSnapshot } from "@/types";

const reviewOutcomes = new Set(["failed", "interrupted", "partial", "blocked", "uncertain",
  "missing_capability", "unverified", "submitted"]);

export function needsWorkReview(task: TaskSnapshot) {
  if (task.parent_task_id != null || !task.visible_to_user || !TERMINAL_TASK_STATUSES.has(task.status)) return false;
  const legacy = task.status === "done"
    ? task.result?.outcome ?? (task.handler_name === "goal_workflow" ? "unverified" : "finished")
    : task.status;
  return reviewOutcomes.has(task.objective_outcome?.state ?? String(legacy))
    || (!task.objective_outcome && task.status === "done" && task.handler_name === "goal_workflow");
}

export function reviewKey(task: TaskSnapshot) {
  return JSON.stringify([task.user_id, task.id, task.completed_at ?? task.updated_at]);
}

export function visibleWork(tasks: Record<number, TaskSnapshot>, seen: readonly string[]) {
  const rows = Object.values(tasks);
  const active = rows.filter(t => t.parent_task_id == null && t.visible_to_user && ACTIVE_TASK_STATUSES.has(t.status));
  const latest = rows.filter(needsWorkReview).sort((a, b) =>
    Date.parse(b.completed_at ?? b.updated_at) - Date.parse(a.completed_at ?? a.updated_at)
    || b.id - a.id)[0];
  return { active, review: latest && !seen.includes(reviewKey(latest)) ? latest : undefined };
}
