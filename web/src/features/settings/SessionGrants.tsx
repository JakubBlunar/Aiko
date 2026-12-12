import { useEffect, useState } from "react";
import { api } from "@/api";

export function SessionGrants() {
  const [grants, setGrants] = useState<string[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    void api.workGrants().then(result => { if (active) setGrants(result.grants); })
      .catch(() => { if (active) setError("Could not load session grants."); });
    return () => { active = false; };
  }, []);
  const revoke = async (grant: string) => {
    try {
      await api.revokeWorkGrant(grant);
      setGrants(current => current.filter(value => value !== grant));
      setError("");
    } catch { setError("Could not revoke the grant."); }
  };
  return <section aria-label="Session grants" className="space-y-1 text-sm">
    <h3 className="font-medium">Allowed until restart</h3>
    {error && <p role="alert">{error}</p>}
    {!error && grants.length === 0 && <p className="text-ink-100/60">No session grants.</p>}
    {grants.map(grant => <div key={grant} className="flex items-center justify-between gap-2">
      <span className="break-all">{grant}</span>
      <button type="button" onClick={() => void revoke(grant)} className="underline">Revoke</button>
    </div>)}
  </section>;
}
