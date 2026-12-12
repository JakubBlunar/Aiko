import { useState } from "react";
import { api } from "@/api";
import type { AssistantSettings } from "@/types";

type Search = NonNullable<AssistantSettings["search"]>;

export function SearchCredentials({ search, onSaved, onProvider }: {
  search: Search; onSaved: (search: Search) => void; onProvider: (provider: string) => Promise<void>;
}) {
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lang = search.provider === "langsearch";
  async function save(value: string) {
    setBusy(true);
    setError("");
    try {
      onSaved(await api.saveSearchKey(value));
      setKey("");
    } catch { setError("Could not save search credentials. Check the key and try again."); }
    finally { setBusy(false); }
  }
  return <div className="ml-4 space-y-2 text-xs">
    <label>Search provider <select data-setting="search-provider" value={search.provider} disabled={busy}
      onChange={(e) => void onProvider(e.target.value)}>
      <option value="duckduckgo">DuckDuckGo</option><option value="langsearch">LangSearch</option>
    </select></label>
    <p>{lang && search.has_api_key ? "Search goes to api.langsearch.com."
      : lang ? "No LangSearch key. Searches use DuckDuckGo through DDGS."
      : "Search uses DuckDuckGo through DDGS."}</p>
    <label className="block">LangSearch API key
      <input data-setting="search-key" type="password" autoComplete="new-password" value={key} disabled={busy}
        className="ml-2 rounded bg-black/40 px-2 py-1" onChange={(e) => setKey(e.target.value)} />
    </label>
    <p>{search.environment_key ? "Key supplied by the environment." : search.has_api_key ? "Key set." : "No key set."}</p>
    <div className="flex gap-3"><button type="button" disabled={busy || !key.trim()}
      onClick={() => void save(key.trim())}>Save key</button>
      <button type="button" disabled={busy || !search.has_api_key || search.environment_key}
        onClick={() => void save("")}>Clear saved key</button></div>
    {search.key_in_file && <p role="status">The keychain was unavailable. The key is stored in config/user.json.</p>}
    {error && <p role="alert">{error}</p>}
  </div>;
}
