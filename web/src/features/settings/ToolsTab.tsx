import type { AssistantSettings } from "@/types";
import { Toggle } from "@/components/Toggle";
import { Section } from "./SettingsSection";
import { SettingsSections } from "./SettingsSections";
import { RemindersPanel } from "./RemindersPanel";
import { CalendarPanel } from "./CalendarPanel";
import { PluginsSection } from "./plugins/PluginsSection";
import { SearchCredentials } from "./SearchCredentials";

export interface ToolsTabProps {
  settings: AssistantSettings;
  onSearch: (search: NonNullable<AssistantSettings["search"]>) => void;
  apply: (patch: Record<string, unknown>) => Promise<void>;
}

/**
 * Tool permissions, plugins and reminders in focused settings subtabs.
 */
export function ToolsTab({ settings, apply, onSearch }: ToolsTabProps) {
  const toolsEnabled = settings.tools?.enabled ?? true;
  return (
    <SettingsSections area="Tools" sections={[
      { id: "permissions", label: "Permissions", content: (<Section title="Tools">
      <p className="text-[11px] text-ink-100/50">
        Tools let Aiko reach for fresh facts before answering: the current
        time, your notebook, or the public web. Disable any she shouldn't use.
      </p>
      <Toggle
        className="mt-1"
        checked={toolsEnabled}
        onChange={(checked) => void apply({ tools: { enabled: checked } })}
      >
        Tools enabled
      </Toggle>
      <Toggle
        className="ml-4"
        checked={settings.tools?.get_time ?? true}
        disabled={!toolsEnabled}
        onChange={(checked) => void apply({ tools: { get_time: checked } })}
      >
        get_time — current date/time
      </Toggle>
      <Toggle
        className="ml-4"
        checked={settings.tools?.recall ?? true}
        disabled={!toolsEnabled}
        onChange={(checked) => void apply({ tools: { recall: checked } })}
      >
        recall — search Aiko's notebook
      </Toggle>
      <Toggle
        className="ml-4"
        checked={settings.tools?.web_search ?? true}
        disabled={!toolsEnabled}
        onChange={(checked) => void apply({ tools: { web_search: checked } })}
      >
        Search the web
      </Toggle>
      {settings.search && <SearchCredentials search={settings.search} onSaved={onSearch}
        onProvider={(provider) => apply({ search: { provider } })} />}
      <Toggle
        className="ml-4"
        checked={settings.tools?.reminders ?? true}
        disabled={!toolsEnabled}
        onChange={(checked) => void apply({ tools: { reminders: checked } })}
      >
        reminders - set and cancel by request
      </Toggle>
      <Toggle
        className="ml-4"
        checked={settings.tools?.calendar ?? false}
        disabled={!toolsEnabled}
        onChange={(checked) => void apply({ tools: { calendar: checked } })}
      >
        calendar — read and manage local appointments
      </Toggle>
      {settings.tools?.available && settings.tools.available.length > 0 ? (
        <div className="rounded-md bg-white/[0.02] px-3 py-2 text-[11px] text-ink-100/60">
          Active: {settings.tools.available.join(", ")}
        </div>
      ) : (
        <div className="rounded-md bg-white/[0.02] px-3 py-2 text-[11px] text-ink-100/50 italic">
          No tools currently available.
        </div>
      )}
      </Section>) },
      { id: "plugins", label: "Plugins", content: <PluginsSection /> },
      { id: "reminders", label: "Reminders", content: <RemindersPanel /> },
      { id: "calendar", label: "Calendar", content: <CalendarPanel /> },
    ]} />
  );
}
