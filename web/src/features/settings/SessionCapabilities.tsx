import { useEffect, useRef, useState } from "react";
import { api } from "@/api";
import { subscribePluginsUpdated } from "./plugins/updates";

const labels: Record<string, string> = {
  calendar: "Calendar", reminders: "Reminders", time: "Date and time", recall: "Recall memories",
  journal: "Write in her diary", world: "Interact with her home", goals: "Manage goals",
  tasks: "Run workflows", weather: "Check the weather", activity: "Check desktop activity",
  math: "Calculate",
};

export function SessionCapabilities({ settingsRevision }: { settingsRevision: object }) {
  const section = useRef<HTMLElement>(null);
  const [snapshot, setSnapshot] = useState<Awaited<ReturnType<typeof api.sessionCapabilities>> | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let generation = 0;
    async function refresh() {
      if (document.hidden || section.current?.closest('[hidden]')) return;
      const request = ++generation;
      try {
        const result = await api.sessionCapabilities();
        if (generation === request) { setSnapshot(result); setFailed(false); }
      } catch {
        if (generation === request) { setSnapshot(null); setFailed(true); }
      }
    }
    void refresh();
    const panel = section.current?.closest('[role="tabpanel"]');
    const observer = new MutationObserver(refresh);
    if (panel) observer.observe(panel, { attributes: true, attributeFilter: ["hidden"] });
    const unsubscribe = subscribePluginsUpdated(refresh);
    document.addEventListener("visibilitychange", refresh);
    const timer = window.setInterval(refresh, 15000);
    return () => {
      generation++;
      unsubscribe();
      observer.disconnect();
      document.removeEventListener("visibilitychange", refresh);
      clearInterval(timer);
    };
  }, [settingsRevision]);

  const capabilities = snapshot?.families.map(family => labels[family]).filter(Boolean) ?? [];
  const provider = snapshot?.search_provider;
  const search = provider === "langsearch" ? "LangSearch" : provider === "duckduckgo" ? "DuckDuckGo" : provider;

  return <section ref={section} aria-label="Available in this session" className="space-y-2 rounded-md border border-white/10 p-3 text-xs">
    <h3 className="font-medium">Available in this session</h3>
    {!snapshot ? <p>{failed ? "Couldn’t read the current capabilities." : "Checking availability…"}</p> : <>
      {capabilities.length > 0 && <p>{capabilities.join(" · ")}</p>}
      <p>Web search: {snapshot.families.includes("web") ? search ?? "Available" : "Off"}</p>
      <p>Browser: {snapshot.plugins_known ? snapshot.browser_connected ? "Connected" : "Disconnected" : "Status unavailable"}</p>
      <div>Folders: {!snapshot.plugins_known ? "Status unavailable" : snapshot.folders.length === 0 ? "None mounted" :
        <ul className="list-disc space-y-1 pl-5">{snapshot.folders.map((folder, i) => <li key={i} className="break-all">
          {folder.name && <span>{folder.name} · </span>}{folder.path}
          {" · "}{folder.mode === "read_only" ? "Read only" : folder.mode === "read_write" ? "Read and write" : "Access"}
          {folder.scope && <span className="block">Allowed paths: {folder.scope.join(", ") || "None"}</span>}
        </li>)}</ul>}</div>
      <p>{snapshot.chat.local === null ? "Chat destination unavailable."
        : snapshot.chat.local ? "Chat runs on this computer."
        : <>Chat sends this turn’s history and included memories to <strong className="break-all">{snapshot.chat.host}</strong>.</>}</p>
    </>}
  </section>;
}
