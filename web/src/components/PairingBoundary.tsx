import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { desktop } from "@/desktop/commands";
import { onPairingRequired, pairDevice, requiresPairing } from "@/desktop/pairing";

export function PairingBoundary({ children }: { children: ReactNode }) {
  const [state, setState] = useState<"connecting" | "pair" | "ready">("connecting");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let checking = false;
    async function check() {
      if (checking || stopped) return;
      clearTimeout(timer);
      checking = true;
      try {
        const needed = await requiresPairing();
        if (!stopped) { setError(""); setState(needed ? "pair" : "ready"); }
      } catch {
        if (!stopped) {
          setError("Waiting for the computer running Aiko.");
          timer = setTimeout(check, 3000);
        }
      } finally { checking = false; }
    }
    void desktop.ensureBackendRunning().then(() => { if (!stopped) void check(); });
    const unsubscribe = onPairingRequired(() => { if (!stopped) void check(); });
    return () => {
      stopped = true; clearTimeout(timer); unsubscribe();
    };
  }, []);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError("");
    try { await pairDevice(secret); setSecret(""); setState("ready"); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not pair this device."); }
    finally { setBusy(false); }
  }
  if (state === "ready") return <>{children}</>;
  return <main className="grid min-h-screen place-items-center bg-[#100c19] p-5 text-ink-100">
    {state === "connecting" ? <p role="status">{error || "Connecting to Aiko…"}</p> :
      <form className="w-full max-w-sm space-y-4 rounded-lg border border-white/15 p-5" onSubmit={submit}>
        <h1 className="text-xl font-medium">Pair with Aiko</h1>
        <p className="text-sm">On the computer running Aiko, get the pairing key with
          {" "}<code className="break-all">python -m app.core.infra.network_pairing</code>.</p>
        <label className="block text-sm">Pairing key
          <input className="mt-1 block w-full rounded border border-white/20 bg-black/30 p-2"
            type="password" autoComplete="off" value={secret} onChange={e => setSecret(e.target.value)} />
        </label>
        {error && <p role="alert" className="text-sm text-rose-200">{error}</p>}
        <button disabled={busy || !secret.trim()} className="rounded border border-white/20 px-3 py-2 disabled:opacity-40">
          {busy ? "Pairing…" : "Pair device"}
        </button>
      </form>}
  </main>;
}
