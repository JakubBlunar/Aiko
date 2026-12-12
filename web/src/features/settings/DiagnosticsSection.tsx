import { useEffect, useState } from "react";
import { api } from "../../api";
import { debugLog } from "../../log";
import { useAssistantStore } from "../../store";
import type {
  LastSystemPromptResponse,
  MetricsResponse,
  MetricsSnapshot,
} from "../../types";
import { fmtMs } from "@/lib/time";
import { MeterBar } from "@/components/MeterBar";
import { LeadFollowPanel } from "./LeadFollowPanel";
import { PersonaRegressionPanel } from "./PersonaRegressionPanel";
import { BuildVersions } from "./BuildVersions";
import { Section } from "./SettingsSection";

interface DiagnosticsProps {
  metrics: MetricsResponse | null;
  liveLastMetrics: MetricsSnapshot;
  /** Apply a partial settings patch (mirrors the outer drawer's
   * ``apply`` helper). Used by the debug-logging toggle to PATCH
   * ``logging.ui_log_enabled``. */
  onApplyPatch: (patch: Record<string, unknown>) => Promise<void> | void;
  busy: boolean;
}

export function DiagnosticsSection({
  metrics,
  liveLastMetrics,
  onApplyPatch,
  busy,
}: DiagnosticsProps) {
  // Prefer the live store metrics (back-filled with tts_ms via WS) over the
  // /api/metrics snapshot for the "last turn" rows; fall back to /api/metrics
  // if the store is empty (e.g. drawer opened pre-first-turn).
  const last =
    Object.keys(liveLastMetrics).length > 0
      ? liveLastMetrics
      : (metrics?.last ?? {});
  const avg = metrics?.average ?? {};
  const config = metrics?.config;

  const ctxWindow = config?.context_window ?? last.context_window ?? 0;
  const ctxSource = config?.context_source ?? last.context_source ?? "fallback";
  const promptTokens = last.prompt_tokens ?? 0;
  const promptPct =
    typeof last.prompt_pct === "number" && last.prompt_pct > 0
      ? last.prompt_pct
      : promptTokens && ctxWindow
        ? promptTokens / ctxWindow
        : 0;
  const sourceLabel: Record<string, string> = {
    client: "auto-detected from provider",
    ollama_show: "auto-detected from Ollama", // legacy label, kept for back-compat
    config: "from config",
    fallback: "default fallback",
  };

  return (
    <Section title="Diagnostics">
      <BuildVersions />
      <div className="rounded-md border border-white/5 bg-white/[0.02] px-3 py-3">
        <div className="flex items-baseline justify-between gap-2 text-[11px]">
          <span className="font-semibold uppercase tracking-wide text-ink-100/60">
            Context fill
          </span>
          <span className="text-ink-100/50">
            {ctxWindow ? ctxWindow.toLocaleString() : "—"} tokens ·{" "}
            <span className="text-ink-100/40">
              {sourceLabel[ctxSource] ?? ctxSource}
            </span>
          </span>
        </div>
        <div className="mt-2">
          <MeterBar pct={promptPct} />
        </div>
        <div className="mt-1 flex justify-between text-[11px] tabular-nums text-ink-100/60">
          <span>{promptTokens.toLocaleString()} used</span>
          <span>{Math.round(promptPct * 100)}%</span>
        </div>
      </div>

      <div className="rounded-md border border-white/5 bg-white/[0.02] px-3 py-3">
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-100/60">
          Last turn
        </div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[11px] tabular-nums">
          <Stat label="Capture" value={fmtMs(last.capture_ms)} />
          <Stat label="STT" value={fmtMs(last.stt_ms)} />
          <Stat label="LLM" value={fmtMs(last.llm_ms)} />
          <Stat label="TTS" value={fmtMs(last.tts_ms)} />
          <Stat label="Total" value={fmtMs(last.total_ms)} />
          <Stat
            label="Tokens/sec"
            value={
              last.tokens_per_second
                ? `${last.tokens_per_second.toFixed(1)}`
                : "—"
            }
          />
          <Stat
            label="Prompt"
            value={(last.prompt_tokens ?? 0).toLocaleString()}
          />
          <Stat
            label="Completion"
            value={(last.completion_tokens ?? 0).toLocaleString()}
          />
          <Stat
            label="Reasoning"
            value={
              last.reasoning_tokens == null
                ? "Not reported"
                : last.reasoning_tokens.toLocaleString()
            }
          />
          <Stat
            label="Answer tokens"
            value={
              last.answer_tokens == null
                ? "Not reported"
                : last.answer_tokens.toLocaleString()
            }
          />
        </div>
      </div>

      <div className="rounded-md border border-white/5 bg-white/[0.02] px-3 py-3">
        <div className="mb-2 flex items-baseline justify-between text-[11px] font-semibold uppercase tracking-wide text-ink-100/60">
          <span>Last 10 turns (avg)</span>
          {"window" in avg ? (
            <span className="text-[10px] font-normal normal-case text-ink-100/40">
              window={(avg as { window?: number }).window ?? 0}
            </span>
          ) : null}
        </div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[11px] tabular-nums">
          <Stat label="Capture" value={fmtMs(avg.capture_ms)} />
          <Stat label="STT" value={fmtMs(avg.stt_ms)} />
          <Stat label="LLM" value={fmtMs(avg.llm_ms)} />
          <Stat label="TTS" value={fmtMs(avg.tts_ms)} />
          <Stat label="Total" value={fmtMs(avg.total_ms)} />
          <Stat
            label="Tokens/sec"
            value={
              avg.tokens_per_second
                ? `${avg.tokens_per_second.toFixed(1)}`
                : "—"
            }
          />
          <Stat
            label="Prompt avg"
            value={
              avg.prompt_tokens
                ? Math.round(avg.prompt_tokens).toLocaleString()
                : "—"
            }
          />
          <Stat
            label="Fill avg"
            value={
              avg.prompt_pct ? `${Math.round(avg.prompt_pct * 100)}%` : "—"
            }
          />
        </div>
      </div>

      <div className="rounded-md border border-white/5 bg-white/[0.02] px-3 py-3">
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-100/60">
          Summary state
        </div>
        <div className="space-y-1 text-[11px]">
          <RowMini label="Active" value={last.summary_active ? "yes" : "no"} />
          <RowMini
            label="Messages covered"
            value={String(last.summary_messages ?? 0)}
          />
          <RowMini
            label="Compactions this session"
            value={String(last.compactions_total ?? 0)}
          />
          <RowMini
            label="Last turn compacted"
            value={last.compaction_triggered ? "yes" : "no"}
          />
          <RowMini
            label="Dropped from history"
            value={String(last.history_dropped_count ?? 0)}
          />
          {config ? (
            <>
              <RowMini
                label="Compaction threshold"
                value={`${Math.round(config.max_prompt_tokens_pct * 100)}%`}
              />
              <RowMini
                label="Summary idle"
                value={`${config.summary_idle_seconds}s`}
              />
            </>
          ) : null}
        </div>
      </div>

      <LastPromptBlock />

      <PersonaRegressionPanel />

      <LeadFollowPanel />

      <DebugLoggingBlock onApplyPatch={onApplyPatch} busy={busy} />
    </Section>
  );
}

interface DebugLoggingBlockProps {
  onApplyPatch: (patch: Record<string, unknown>) => Promise<void> | void;
  busy: boolean;
}

/**
 * Debug-logging block inside ``Diagnostics``.
 *
 * The toggle PATCHes ``logging.ui_log_enabled`` so the change persists
 * on the backend; the WS ``logging_settings_changed`` broadcast then
 * flips :func:`debugLog.setEnabled` on every connected tab (this one
 * included, via :file:`useAssistantSocket.ts`). The local "Download"
 * + "Clear" buttons operate on the in-memory ring buffer so they work
 * even when the backend is offline.
 *
 * We poll :func:`debugLog.size` once a second to drive the entry
 * counter without subscribing every keystroke; the cost is one
 * function call per render frame instead of a Zustand subscription
 * that would re-render the whole drawer on every push.
 */
function DebugLoggingBlock({ onApplyPatch, busy }: DebugLoggingBlockProps) {
  const loggingSettings = useAssistantStore((s) => s.loggingSettings);
  const enabled = loggingSettings.ui_log_enabled;
  const [clearStatus, setClearStatus] = useState("");
  const [clearing, setClearing] = useState(false);

  // Counter ticks at ~1Hz when the toggle is on so the user sees the
  // buffer grow as they reproduce. When off we still refresh once so
  // the displayed count matches whatever the ring had at the moment
  // of disabling.
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!enabled) {
      setTick((t) => t + 1);
      return;
    }
    const handle = window.setInterval(() => setTick((t) => t + 1), 1000);
    return () => window.clearInterval(handle);
  }, [enabled]);
  // `tick` is read implicitly via the snapshot below; the variable is
  // referenced here so the linter doesn't warn it's unused.
  void tick;

  const size = debugLog.size();
  const lastFlush = debugLog.lastFlushAt();
  const lastFlushLabel = lastFlush
    ? `${Math.max(0, Math.round((Date.now() - lastFlush) / 1000))}s ago`
    : "—";

  const handleToggle = (next: boolean) => {
    void onApplyPatch({ logging: { ui_log_enabled: next } });
  };

  return (
    <div className="rounded-md border border-white/5 bg-white/[0.02] px-3 py-3">
      <div className="mb-2 flex items-baseline justify-between text-[11px] font-semibold uppercase tracking-wide text-ink-100/60">
        <span>Debug logging</span>
        <span className="text-[10px] font-normal normal-case text-ink-100/40">
          UI → app.log
        </span>
      </div>
      <p className="mb-3 text-[11px] leading-snug text-ink-100/55">
        Captures WS events, avatar channel decisions, and settings changes into{" "}
        <code className="font-mono text-ink-100/70">data/app.log</code> with a{" "}
        <code className="font-mono text-ink-100/70">[ui]</code> prefix. Leave
        off in normal use; flip on, reproduce a bug, then share the log file.
      </p>
      <label className="flex cursor-pointer items-center gap-2 text-[12px] text-ink-100/85">
        <input
          type="checkbox"
          checked={enabled}
          onChange={(e) => handleToggle(e.target.checked)}
          disabled={busy}
          className="h-4 w-4 accent-violet-400"
        />
        Enable debug logging
      </label>
      <label className="mt-2 flex items-center gap-2 text-xs">
        <input type="checkbox" checked={!!loggingSettings.private_text_enabled} disabled={busy}
          onChange={(e) => void onApplyPatch({ logging: { private_text_enabled: e.target.checked } })} />
        Include private text in local diagnostics
      </label>
      <p className="text-xs text-ink-100/60">Includes full replies, privacy-filter previews, removed words, and diary entries.
        Switching off affects future entries.</p>
      <button type="button" className="mt-2 rounded border border-white/20 px-2 py-1 text-xs"
        disabled={clearing} onClick={async () => {
          if (!window.confirm("Clear app logs, crash reports, and minidumps in Aiko’s data folder?")) return;
          setClearing(true);
          try { const result = await api.clearDiagnosticFiles(); setClearStatus(`Cleared ${result.cleared} diagnostic files.`); }
          catch { setClearStatus("Could not clear all diagnostic files."); }
          finally { setClearing(false); }
        }}>Clear diagnostic files</button>
      <p role="status" className="text-xs">{clearStatus}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px]">
        <button
          type="button"
          onClick={() => debugLog.download()}
          disabled={size === 0}
          className="rounded border border-white/10 bg-white/5 px-2 py-1 text-ink-100/80 transition hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Download buffer
        </button>
        <button
          type="button"
          onClick={() => {
            debugLog.clear();
            setTick((t) => t + 1);
          }}
          disabled={size === 0}
          className="rounded border border-white/10 bg-white/5 px-2 py-1 text-ink-100/80 transition hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Clear
        </button>
        <span className="ml-auto text-ink-100/50 tabular-nums">
          {size.toLocaleString()} entries · last flush {lastFlushLabel}
        </span>
      </div>
    </div>
  );
}

/**
 * Last-turn system prompt inspector.
 *
 * Fetches ``GET /api/debug/last-prompt`` on demand (not a live feed —
 * the prompt can be several KB, so it never rides the metrics WS
 * broadcast). Lets the user confirm exactly what went into
 * ``messages[0]`` last turn: persona, memory blocks, inner-life
 * surfaces, tool context, etc.
 */
function LastPromptBlock() {
  const [snapshot, setSnapshot] = useState<LastSystemPromptResponse | null>(
    null,
  );
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getLastSystemPrompt();
      setSnapshot(data);
      setOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load prompt");
    } finally {
      setLoading(false);
    }
  };

  const copy = async () => {
    if (!snapshot?.prompt) return;
    try {
      await navigator.clipboard.writeText(snapshot.prompt);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard can be blocked (insecure origin / permissions); the
      // prompt is still visible for manual selection, so swallow.
    }
  };

  const capturedLabel =
    snapshot?.captured_at != null
      ? `${Math.max(0, Math.round(Date.now() / 1000 - snapshot.captured_at))}s ago`
      : "—";
  const hasPrompt = !!snapshot?.prompt;

  return (
    <div className="rounded-md border border-white/5 bg-white/[0.02] px-3 py-3">
      <div className="mb-2 flex items-baseline justify-between text-[11px] font-semibold uppercase tracking-wide text-ink-100/60">
        <span>Last-turn system prompt</span>
        <span className="text-[10px] font-normal normal-case text-ink-100/40">
          on demand
        </span>
      </div>
      <p className="mb-3 text-[11px] leading-snug text-ink-100/55">
        Fetches the fully assembled system block sent as{" "}
        <code className="font-mono text-ink-100/70">messages[0]</code> on the
        last turn — persona, memory, inner-life surfaces, tool context. Use it
        to verify everything is passed through correctly.
      </p>
      <div className="flex flex-wrap items-center gap-2 text-[11px]">
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="rounded border border-white/10 bg-white/5 px-2 py-1 text-ink-100/80 transition hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {loading ? "Loading…" : snapshot ? "Refresh" : "Fetch"}
        </button>
        {snapshot ? (
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            className="rounded border border-white/10 bg-white/5 px-2 py-1 text-ink-100/80 transition hover:bg-white/10"
          >
            {open ? "Hide" : "Show"}
          </button>
        ) : null}
        {hasPrompt ? (
          <button
            type="button"
            onClick={() => void copy()}
            className="rounded border border-white/10 bg-white/5 px-2 py-1 text-ink-100/80 transition hover:bg-white/10"
          >
            {copied ? "Copied" : "Copy"}
          </button>
        ) : null}
        {snapshot ? (
          <span className="ml-auto text-ink-100/50 tabular-nums">
            {snapshot.system_tokens.toLocaleString()} tok · {snapshot.mode} ·{" "}
            {capturedLabel}
          </span>
        ) : null}
      </div>
      {error ? (
        <p className="mt-2 text-[11px] text-rose-300/80">{error}</p>
      ) : null}
      {open && snapshot ? (
        hasPrompt ? (
          <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-words rounded border border-white/5 bg-black/30 p-2 font-mono text-[10.5px] leading-snug text-ink-100/75">
            {snapshot.prompt}
          </pre>
        ) : (
          <p className="mt-2 text-[11px] text-ink-100/50">
            No prompt captured yet — send a message first.
          </p>
        )
      ) : null}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-2">
      <span className="text-ink-100/55">{label}</span>
      <span className="text-ink-100/85">{value}</span>
    </div>
  );
}

function RowMini({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between text-[11px]">
      <span className="text-ink-100/55">{label}</span>
      <span className="font-mono text-ink-100/80">{value}</span>
    </div>
  );
}
