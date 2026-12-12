import { useEffect, useRef, useState } from "react";
import { SETTINGS_GROUPS, type SettingsTabId } from "./SettingsNavigation";
import { useSettingsNavigation } from "./SettingsSections";
import { MEMORY_SUB_TABS } from "./memorySections";

interface Destination {
  tab: SettingsTabId;
  area: string;
  label: string;
  section?: string;
  target?: string;
}

const sections: Partial<Record<SettingsTabId, Record<string, string>>> = {
  models: { routes: "Model routes", providers: "Providers", usage: "Provider usage", diagnostics: "Diagnostics and builds" },
  tools: { permissions: "Permissions", plugins: "Plugins", reminders: "Reminders", calendar: "Calendar" },
  voice: { speech: "Speech and TTS", devices: "Audio devices", microphone: "Microphone processing", listening: "Turn detection" },
  behavior: { interaction: "Interaction", initiative: "Initiative and proactive nudges", awareness: "Activity awareness" },
  avatar: { appearance: "Appearance", accessories: "Accessories", window: "Desktop window", touch: "Touch and reactions" },
  world: { overview: "Room overview", "idle-life": "Idle life", items: "Belongings and books", home: "Home shop",
    apartment: "Apartment", rhythm: "Rhythm", weather: "Weather and location", places: "Places" },
  memory: Object.fromEntries(MEMORY_SUB_TABS.map((row) => [row.id, row.label])),
};
const destinations: Destination[] = SETTINGS_GROUPS.flatMap((group) => group.tabs.flatMap(({ id: tab, label: area }) => [
  { tab, area, label: area },
  ...Object.entries(sections[tab] ?? {}).map(([section, label]) => ({ tab, area, section, label, target: `${area}-${section}` })),
]));
destinations.push(
  { tab: "memory", area: "Memory", section: "memories", label: "Turn memory on", target: "memory-recovery" },
  { tab: "tools", area: "Tools", section: "permissions", label: "Web search provider", target: "search-provider" },
  { tab: "tools", area: "Tools", section: "permissions", label: "LangSearch API key", target: "search-key" },
  { tab: "voice", area: "Voice", section: "devices", label: "Microphone input device", target: "input-device" },
  { tab: "voice", area: "Voice", section: "devices", label: "Speaker output device", target: "output-device" },
);

export function SettingsSearch({ onSelect }: { onSelect: (tab: SettingsTabId) => void }) {
  const navigation = useSettingsNavigation();
  const root = navigation?.scrollRoot;
  const [query, setQuery] = useState("");
  const [jump, setJump] = useState<Destination | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const words = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const matches = words.length ? destinations.filter((item) => words.every((word) =>
    `${item.area} ${item.label}`.toLowerCase().includes(word))) : [];

  function choose(item: Destination) {
    onSelect(item.tab);
    if (item.section) navigation?.select(item.area, item.section);
    setQuery("");
    setJump({ ...item });
  }
  useEffect(() => {
    const panel = root?.current;
    if (!jump || !panel) return;
    let highlighted: HTMLElement | null = null;
    const findControl = () => {
      const selectors = [
        jump.target && `[data-setting="${jump.target}"]`,
        jump.tab === "memory" && '[data-setting="memory-recovery"]',
        !jump.target && jump.section && `[data-setting="${jump.area}-${jump.section}"]`,
        !jump.target && 'button, select, input, [tabindex="-1"]',
      ].filter((selector): selector is string => !!selector);
      for (const selector of selectors) {
        const control = Array.from(panel.querySelectorAll<HTMLElement>(selector)).find((el) => el.getClientRects().length);
        if (!control) continue;
        control.focus({ preventScroll: true });
        control.scrollIntoView({ block: "nearest" });
        control.classList.add("outline", "outline-2", "outline-amber-300");
        highlighted = control;
        return true;
      }
      return false;
    };
    const observer = new MutationObserver(() => { if (findControl()) observer.disconnect(); });
    if (!findControl()) observer.observe(panel, { childList: true, subtree: true, attributes: true });
    const timer = window.setTimeout(() => setJump(null), 3000);
    return () => {
      observer.disconnect();
      highlighted?.classList.remove("outline", "outline-2", "outline-amber-300");
      window.clearTimeout(timer);
    };
  }, [jump, root]);
  return <div className="relative px-5 pb-2">
    <input ref={input} type="search" aria-label="Find a setting" placeholder="Find a setting"
      className="w-full rounded border border-white/15 bg-black/30 px-3 py-1 text-sm"
      value={query} onChange={(e) => setQuery(e.target.value)}
      onKeyDown={(e) => {
        if (e.key === "Escape" && query) { e.stopPropagation(); setQuery(""); }
        if (e.key === "Enter" && matches.length) { e.preventDefault(); choose(matches[0]); }
      }} />
    {words.length > 0 && <div className="absolute inset-x-5 z-30 max-h-52 overflow-auto rounded bg-slate-900 p-2 shadow-lg"
      onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setQuery(""); input.current?.focus(); } }}>
      {!matches.length && <span role="status">No matching settings</span>}
      {matches.map((item) => <button key={`${item.tab}-${item.label}`} type="button" onClick={() => choose(item)}
        className="block w-full px-2 py-1 text-left text-sm hover:bg-white/10 focus:bg-white/10">
        {item.label}{item.section && <small className="ml-2 opacity-70">{item.area}</small>}
      </button>)}
    </div>}
  </div>;
}
