import { useState } from "react";
import { api } from "@/api";
import type { JournalGoal } from "@/types";
import { formatRelative } from "../SettingsSection";
import { useAsyncResource } from "@/hooks/useAsyncResource";
import { CheckboxField } from "@/components/CheckboxField";
import { Panel } from "@/components/Panel";
import { RefreshButton } from "@/components/RefreshButton";
import { ErrorBanner } from "@/components/ErrorBanner";
import { EmptyState } from "@/components/EmptyState";

const buttonClass = "rounded border border-white/15 px-2 py-1 hover:border-ink-400 disabled:opacity-40";
type GoalChange = { summary: string } | { archived: boolean };
const sourceLabels: Record<string, string> = {
  self_tag: "From conversation", tool: "Added in chat", worker_bootstrap: "From idle reflection",
  onboarding_seed: "From onboarding", user: "Added by you",
};

export function GoalCard({ goal, busy, onChange }: {
  goal: JournalGoal;
  busy: boolean;
  onChange: (id: number, revision: string, change: GoalChange) => Promise<boolean>;
}) {
  const [edit, setEdit] = useState<{ summary: string; revision: string } | null>(null);
  const stale = edit != null && edit.revision !== goal.revision;
  return (
    <li className="space-y-2 rounded border border-white/10 bg-white/[0.03] px-3 py-2 text-xs">
      <div className="flex items-baseline justify-between gap-2">
        <span className="min-w-0 break-words font-medium">{goal.summary}</span>
        {goal.archived && <span className="shrink-0 text-amber-300/80">Archived</span>}
      </div>
      {goal.progress.map((entry) => (
        <p key={entry.label} className="break-words text-ink-100/70">
          <strong>{entry.label}</strong> · <time dateTime={entry.at}>{formatRelative(entry.at)}</time>
          <span className="block">{entry.text}</span>
        </p>
      ))}
      <div className="flex flex-wrap gap-x-3 text-[11px] text-ink-100/50">
        <span>Added {formatRelative(goal.created_at)}</span>
        {goal.source && <span>{sourceLabels[goal.source] ?? goal.source.replaceAll("_", " ")}</span>}
        {goal.reflection_count > 0 && <span>{goal.reflection_count} {goal.reflection_count === 1 ? "reflection" : "reflections"}</span>}
      </div>
      {edit ? (
        <form className="space-y-2" onSubmit={async (event) => {
          event.preventDefault();
          if (await onChange(goal.id, edit.revision, { summary: edit.summary.trim() })) setEdit(null);
        }}>
          <label className="block">Goal summary
            <textarea autoFocus required minLength={4} value={edit.summary} disabled={busy}
              onChange={(event) => setEdit({ ...edit, summary: event.target.value })}
              className="mt-1 block w-full rounded border border-white/20 bg-transparent p-2" />
          </label>
          {stale && <p role="status">This goal changed. Cancel this edit to use the current wording.</p>}
          <div className="flex gap-2">
            <button type="submit" className={buttonClass} disabled={busy || stale || edit.summary.trim().length < 4}>Save</button>
            <button type="button" className={buttonClass} disabled={busy} onClick={() => setEdit(null)}>Cancel edit</button>
          </div>
        </form>
      ) : (
        <div className="flex gap-2">
          <button type="button" className={buttonClass} disabled={busy}
            onClick={() => setEdit({ summary: goal.summary, revision: goal.revision })}>Edit</button>
          <button type="button" className={buttonClass} disabled={busy}
            onClick={() => void onChange(goal.id, goal.revision, { archived: !goal.archived })}>
            {goal.archived ? "Restore" : "Archive"}
          </button>
        </div>
      )}
    </li>
  );
}

export function GoalsPanel() {
  const [busy, setBusy] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const { data: { goals }, loading, error, setError, refresh } = useAsyncResource(
    api.listGoals, { goals: [] as JournalGoal[] },
  );
  async function perform(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await refresh();
      return true;
    } catch (reason) {
      await refresh();
      setError(String(reason));
      return false;
    } finally { setBusy(false); }
  }
  const active = goals.filter((goal) => !goal.archived);
  const visible = showArchived ? goals : active;
  const pending = busy || loading;
  return (
    <Panel>
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-medium">Long-term goals <span className="text-ink-100/50">({active.length} active)</span></span>
        <div className="flex flex-wrap items-center gap-2">
          <CheckboxField className="gap-1" checked={showArchived} onChange={setShowArchived}>Show archived</CheckboxField>
          <RefreshButton onClick={() => void perform(api.runGoalWorker)} loading={pending} label="Reflect now" />
          <RefreshButton onClick={refresh} loading={pending} />
        </div>
      </div>
      {error && <ErrorBanner compact>{error}</ErrorBanner>}
      {!visible.length && !loading && !error && <EmptyState>{showArchived ? "No goals yet." : "No active goals."}</EmptyState>}
      <ul className="space-y-2">
        {visible.map((goal) => <GoalCard key={goal.id} goal={goal} busy={pending}
          onChange={(id, revision, change) => perform(() => api.changeGoal(id, revision, change))} />)}
      </ul>
    </Panel>
  );
}
