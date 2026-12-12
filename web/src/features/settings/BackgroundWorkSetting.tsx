import { useEffect, useState } from "react";
import { api } from "@/api";

export function BackgroundWorkSetting({ running }: { running: boolean }) {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    void api.workSettings().then(result => { if (active) setEnabled(result.enabled); })
      .catch(() => { if (active) setError("Could not load background work settings."); });
    return () => { active = false; };
  }, []);
  const change = async (value: boolean) => {
    const previous = enabled;
    setEnabled(value); setBusy(true);
    try { setEnabled((await api.setWorkEnabled(value)).enabled); setError(""); }
    catch { setEnabled(previous); setError("Could not save the background work setting."); }
    finally { setBusy(false); }
  };
  return <div className="space-y-1 text-sm">
    <label className="flex items-center gap-2"><input type="checkbox" checked={enabled ?? running}
      disabled={busy || enabled == null} onChange={event => void change(event.target.checked)} />
      Enable background work on startup</label>
    {!running && <p>Background work is off.</p>}
    {!busy && enabled != null && enabled !== running && <p>Restart Aiko to apply this change.</p>}
    {error && <p role="alert">{error}</p>}
  </div>;
}
