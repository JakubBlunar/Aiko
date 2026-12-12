import { useEffect, useState } from "react";
import { api } from "../../api";

export function MemoryRecovery() {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let current = true;
    api.getSettings().then(({ memory }) => { if (current) setEnabled(memory?.enabled ?? false); })
      .catch(() => { if (current) setError("Could not check the saved memory setting."); });
    return () => { current = false; };
  }, []);
  async function enable() {
    setBusy(true);
    setError("");
    try {
      const result = await api.patchSettings({ memory: { enabled: true } });
      if (!result.memory?.enabled) throw new Error();
      setEnabled(true);
    } catch { setError("Could not enable memory. Try again."); }
    finally { setBusy(false); }
  }
  return <div data-setting="memory-recovery" tabIndex={-1} className="space-y-2 text-sm">
    <p role="status">{enabled ? "Memory is enabled in settings. Restart Aiko to resume extraction and embedding."
      : enabled === false ? "Long-term memory is turned off." : "Long-term memory is unavailable."}</p>
    {enabled !== true && (enabled === false || error) && <button type="button" disabled={busy}
      onClick={() => void enable()} className="rounded border border-white/20 px-3 py-1">
      Turn memory on
    </button>}
    {error && <p role="alert">{error}</p>}
  </div>;
}
