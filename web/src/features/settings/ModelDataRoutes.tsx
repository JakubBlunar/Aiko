import { useEffect, useState } from "react";
import { api } from "@/api";
import type { LlmProvider, ModelDataRoute } from "@/types";

const roles: Record<string, [string, string]> = {
  main_chat: ["Chat", "conversation and recalled context"],
  worker_default: ["Background workers", "transcripts, memories and titles"],
  workflow: ["Workflows", "task instructions and supporting context"],
  live_policy: ["Live policy", "live conversation context"],
  embedding: ["Embeddings", "messages, memories and document chunks"],
};

export function ModelDataRoutes({ providers }: { providers: LlmProvider[] }) {
  const [data, setData] = useState<Awaited<ReturnType<typeof api.modelDataRoutes>>>();
  const [draft, setDraft] = useState<{ provider: string; model: string }>();
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let generation = 0;
    async function refresh() {
      const current = ++generation;
      try {
        const result = await api.modelDataRoutes();
        if (generation === current) setData(result);
      } catch {
        if (generation === current) setNotice("Could not read the active model destinations.");
      }
    }
    void refresh();
    window.addEventListener("aiko:llm-settings-changed", refresh);
    return () => { ++generation; window.removeEventListener("aiko:llm-settings-changed", refresh); };
  }, [providers]);

  const embedding = data?.routes.find(row => row.role === "embedding");
  const workers = data?.routes.filter(row => row.role !== "embedding" && row.requires_approval) ?? [];
  const provider = draft?.provider ?? embedding?.provider_id ?? "";
  const model = draft?.model ?? embedding?.model ?? "";
  const destination = data?.destinations[provider];
  const outbound = data?.routes.filter(row => row.external) ?? [];

  async function save(row: ModelDataRoute, revoke = false) {
    const isEmbedding = row.role === "embedding";
    const origin = isEmbedding ? destination?.origin : row.origin;
    if (!origin) return;
    const external = isEmbedding ? !destination?.local : row.requires_approval;
    const confirmed = !!external && !revoke;
    if (confirmed && !window.confirm(`Allow ${roles[row.role][1]} to be sent to ${origin}?`)) return;
    setBusy(true);
    setNotice("");
    try {
      const result = await api.setModelDataRoute(row.role, {
        provider_id: isEmbedding ? provider : row.provider_id,
        origin, model: isEmbedding ? model : row.model, confirmed,
      });
      setData(current => current && { ...current, routes: result.routes });
      setDraft(undefined);
      setNotice(revoke ? "Permission removed for future requests." : "Route settings saved.");
    } catch (e) { setNotice(String(e)); }
    finally { setBusy(false); }
  }

  return <section aria-label="Model data destinations" className="space-y-2 rounded-md border border-white/10 p-3 text-xs">
    <h3 className="font-semibold">Model data leaving this device</h3>
    {!data && <p>Checking active routes…</p>}
    {data && (outbound.length ? <ul className="space-y-1">
      {outbound.map(row => <li key={row.role} className="break-words">
        <strong>{roles[row.role]?.[0] ?? row.role}</strong> · {row.active_origin} · {roles[row.role]?.[1]}
        {!row.active_allowed && " · Blocked"}
      </li>)}
    </ul> : <p>All active model routes are on this device.</p>)}
    {workers.map(worker => <div key={worker.role}>
      <p>{roles[worker.role][0]} destination · {worker.origin}</p>
      <button disabled={busy} className="underline" onClick={() => void save(worker, worker.confirmed)}>
        {worker.confirmed ? "Revoke" : "Allow"} {worker.role === "live_policy" ? "live policy" : "worker"} {worker.confirmed ? "permission" : "data at this host"}
      </button>
    </div>)}
    {embedding && <fieldset className="space-y-2 border-t border-white/10 pt-2" disabled={busy}>
      <legend className="font-semibold">Embedding route</legend>
      <label className="block">Provider
        <select aria-label="Embedding provider" className="ml-2 max-w-full rounded bg-ink-800 p-1" value={provider}
          onChange={e => setDraft({ provider: e.target.value, model })}>
          {providers.filter(p => data?.destinations[p.id]).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      </label>
      <label className="block">Embedding model
        <input className="ml-2 max-w-full rounded bg-ink-800 p-1" value={model}
          onChange={e => setDraft({ provider, model: e.target.value })} />
      </label>
      {destination && <p className="break-words">Messages, memories and document chunks · {destination.origin}</p>}
      <div className="flex flex-wrap gap-3">
        <button className="underline" disabled={!destination?.origin || !model.trim() ||
          (!draft && embedding.allowed)} onClick={() => void save(embedding)}>Save embedding route</button>
        {!draft && embedding.confirmed && <button className="underline" onClick={() => void save(embedding, true)}>Revoke embedding permission</button>}
      </div>
      {embedding.restart_needed && <p>Restart Aiko to load the saved embedding endpoint and model.</p>}
    </fieldset>}
    {notice && <p role="status">{notice}</p>}
  </section>;
}
