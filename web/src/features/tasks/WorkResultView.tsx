import { useEffect, useState } from "react";
import { api } from "@/api";
import type { WorkResult } from "@/types";

interface Props { taskId: number; onOpenStep?: (id: number) => void }
type View = "rendered" | "source" | "saved";

export function WorkResultView(props: Props) {
  const [view, setView] = useState<View>("rendered");
  return <ResultPage key={`${props.taskId}:${view}`} {...props} view={view} setView={setView} />;
}

/** Fetch result bodies on demand. Paging and copying stay pinned to the first revision. */
function ResultPage({ taskId, onOpenStep, view, setView }: Props & { view: View; setView: (v: View) => void }) {
  const [result, setResult] = useState<WorkResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  useEffect(() => {
    let cancelled = false;
    void api.getWorkResult(taskId, 0, undefined, view).then(page => {
      if (!cancelled) setResult(page);
    }).catch((e: Error) => { if (!cancelled) setError(e.message); });
    return () => { cancelled = true; };
  }, [taskId, view]);

  const read = async (copy: boolean) => {
    if (!result || busy) return;
    setBusy(true); setError("");
    try {
      let content = result.content;
      let offset = result.next_offset;
      while (offset != null) {
        const page = await api.getWorkResult(taskId, offset, result.revision, view);
        content += page.content;
        offset = page.next_offset;
        if (!copy) break;
      }
      if (copy) {
        await navigator.clipboard.writeText(content);
        setCopied(true);
      } else {
        setResult({ ...result, content, next_offset: offset });
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Could not read the saved answer."); }
    finally { setBusy(false); }
  };

  const removeSource = async () => {
    if (!result || busy) return;
    setBusy(true); setError("");
    try {
      await api.deleteWorkSource(taskId, result.revision);
      setView("rendered");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not delete the source."); }
    finally { setBusy(false); }
  };

  return <div className="space-y-3 text-sm">
    {view !== "rendered" && <button type="button" className="underline"
      onClick={() => setView("rendered")}>Back to rendered text</button>}
    {view === "rendered" && result?.has_source && <button type="button" className="underline"
      onClick={() => setView("source")}>View source</button>}
    {view === "rendered" && result?.has_saved_output && <button type="button" className="underline"
      onClick={() => setView("saved")}>View saved output</button>}
    {view === "source" && result && (confirmDelete ? <div className="space-y-2 text-xs">
      <p>Delete the saved source for this step? Its findings may still appear in the job.</p>
      <button type="button" disabled={busy} className="mr-3 underline" onClick={() => setConfirmDelete(false)}>Keep source</button>
      <button type="button" disabled={busy} className="underline" onClick={() => void removeSource()}>Confirm deletion</button>
    </div> : <button type="button" className="ml-3 underline" onClick={() => setConfirmDelete(true)}>Delete saved source</button>)}
    {error && <p role="alert" className="text-rose-300">{error}</p>}
    {!result && !error && <p className="text-ink-100/50">Loading result…</p>}
    {result && <>
      {result.error && <details className="text-rose-300"><summary>Operation error</summary>
        <p className="whitespace-pre-wrap break-words">{result.error}</p></details>}
      <div className="whitespace-pre-wrap break-words leading-relaxed">{result.content || "No result saved yet."}</div>
      {result.truncated && <p className="text-amber-200">Some provider output was omitted or cannot be represented as text; this evidence is partial.</p>}
      {result.next_offset != null && <button type="button" disabled={busy} onClick={() => void read(false)}
        className="rounded border border-white/20 px-3 py-2">Read more</button>}
      {onOpenStep && result.content && <button type="button" disabled={busy} onClick={() => void read(true)}
        className="rounded border border-white/20 px-3 py-2">{copied ? "Copied" : "Copy answer"}</button>}
      {onOpenStep && !!result.citations?.length && <section aria-label="Supporting quotes">
        <h4 className="font-medium">Supporting quotes</h4>
        <ul className="space-y-2">{result.citations.map(({task_id, quote}, index) => <li key={index}>
          <blockquote className="whitespace-pre-wrap break-words border-l border-white/20 pl-2">{quote}</blockquote>
          <button type="button" className="underline" onClick={() => onOpenStep(task_id)}>Step #{task_id}</button>
        </li>)}</ul>
      </section>}
      {result.receipt && <details><summary className="cursor-pointer text-ink-100/60">Operation receipt</summary>
        <pre className="mt-2 whitespace-pre-wrap break-all text-xs">{JSON.stringify(result.receipt, null, 2)}</pre>
        <p className="mt-2 text-xs text-ink-100/50">An acknowledgement records what the tool returned. It does not independently confirm an external change.</p>
      </details>}
    </>}
  </div>;
}
