import { useTasksStore } from "@/stores/useTasksStore";
import { useWorkStore } from "./useWorkStore";
import { reviewKey, visibleWork } from "./workReview";
import { taskOutcomeLabel } from "./taskOutcome";

/** Keep the chat quiet: operations are grouped under their root job. */
export function WorkStatusStrip() {
  const tasks = useTasksStore((s) => s.tasksView.tasksById);
  const show = useWorkStore((s) => s.show);
  const seen = useWorkStore(s => s.seen);
  const acknowledge = useWorkStore(s => s.acknowledge);
  const { active: roots, review } = visibleWork(tasks, seen);
  if (!roots.length && !review) return null;
  const finding = review && (review.error || (typeof review.result?.content === "string" && review.result.content)
    || review.last_message || review.title);
  return <div aria-label="Active work" className="flex shrink-0 gap-2 overflow-x-auto border-b border-white/5 px-4 py-2">
    {roots.map((t) => {
      const waiting = Object.values(tasks).some((child) => child.parent_task_id === t.id && child.status === "awaiting_input");
      return <button key={t.id} type="button" onClick={() => show(t.id)} className="max-w-xs shrink-0 truncate rounded border border-white/10 px-3 py-1 text-xs text-ink-100/70">
        {waiting || t.status === "awaiting_input" ? "Needs answer" : t.status === "paused" ? "Waiting" : "Working"} · {t.title}
      </button>;
    })}
    {review && <div className="flex min-w-0 shrink-0 max-w-full items-center gap-2 rounded border border-amber-300/30 px-2 py-1 text-xs">
      <button type="button" onClick={() => show(review.id)} className="min-w-0 text-left" aria-label={`Open ${review.title}`}>
        <span className="block truncate">{taskOutcomeLabel(review)} · {review.title}</span>
        {finding !== review.title && <span className="block max-w-xs truncate text-ink-100/60">{finding}</span>}
      </button>
      <button type="button" onClick={() => acknowledge(reviewKey(review))} aria-label={`Dismiss ${review.title}`} className="shrink-0 p-1">Dismiss</button>
    </div>}
  </div>;
}
