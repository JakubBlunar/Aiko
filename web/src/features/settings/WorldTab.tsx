import { useMemo, useState } from "react";
import { useAssistantStore } from "../../store";
import {
  WORLD_ACTIVITIES,
  WORLD_KINDS,
  WORLD_POSTURES,
  isWorldPortableKind,
} from "../../types";
import type {
  GroundingLineMode,
  WorldActivity,
  WorldItem,
  WorldPosture,
} from "../../types";
import { CheckboxField } from "@/components/CheckboxField";
import { Toggle } from "@/components/Toggle";
import { Section } from "./SettingsSection";
import { WorldSceneBar } from "./WorldSceneBar";
import { WorldIdleLife } from "./WorldIdleLife";
import { RoomActivityChoices, type RoomActivity } from "./world/RoomActivityChoices";
import { WorldHousehold } from "./WorldHousehold";
import { SharedTable } from "../chat/SharedTable";
import { ApartmentPanel } from "./world/ApartmentPanel";
import { SettingsSections } from "./SettingsSections";
import { WorldItemRow as ItemRow } from "./world/WorldItemRow";
import { BookImport } from "./world/BookImport";
import { WorldWeatherSection as WeatherSection } from "./world/WorldWeatherSection";

import type { GiveDraft, WorldTabProps } from "./world/WorldTabTypes";
export type { GiveDraft, ItemDraft, LocationDraft, WorldTabProps } from "./world/WorldTabTypes";

export function buildQuickGivePresets(
  userDisplayName: string,
): ReadonlyArray<{ label: string; draft: GiveDraft }> {
  const giver = (userDisplayName || "").trim() || "you";
  return [
    {
      label: "🍪 Cookie",
      draft: {
        name: "cookies",
        kind: "food",
        quantity: 1,
        description: "a fresh, warm chocolate-chip cookie",
        location_id: null,
        consumable: true,
      },
    },
    {
      label: "🧸 Plushy",
      draft: {
        name: "plushy",
        kind: "toy",
        quantity: 1,
        description: `a small soft plush, a gift from ${giver}`,
        location_id: null,
        consumable: false,
      },
    },
    {
      label: "🌷 Flower",
      draft: {
        name: "flower",
        kind: "decor",
        quantity: 1,
        description: "a single fresh flower",
        location_id: null,
        consumable: false,
      },
    },
  ];
}

export function WorldTab({
  world,
  busy,
  error,
  onRefresh,
  onPatchState,
  giveOpen,
  setGiveOpen,
  giveDraft,
  setGiveDraft,
  onGiveItem,
  locationsOpen,
  setLocationsOpen,
  itemsOpen,
  setItemsOpen,
  newLocationOpen,
  setNewLocationOpen,
  newLocationDraft,
  setNewLocationDraft,
  onAddLocation,
  editingItemId,
  setEditingItemId,
  itemDraft,
  setItemDraft,
  onSaveItemEdit,
  onDeleteItem,
  onConsumeItem,
  editingLocationId,
  setEditingLocationId,
  locationDraft,
  setLocationDraft,
  onSaveLocationEdit,
  onDeleteLocation,
  onReseedWorld,
  viewingSceneId,
  setViewingSceneId,
  newSceneOpen,
  setNewSceneOpen,
  newSceneDraft,
  setNewSceneDraft,
  onAddScene,
  onSaveSceneEdit,
  onDeleteScene,
  onTravelToScene,
  companion,
  onPatchCompanion,
  weather,
  onPatchWeather,
}: WorldTabProps) {
  const identity = useAssistantStore((s) => s.identity);
  const [activityChoice, setActivityChoice] = useState<RoomActivity | null>(null);
  const sleep = useAssistantStore((s) => s.sleep);
  const quickGivePresets = useMemo(
    () => buildQuickGivePresets(identity?.user_display_name ?? ""),
    [identity?.user_display_name],
  );
  if (!world) {
    return (
      <Section title="World">
        <p className="rounded-md border border-white/5 bg-white/[0.02] px-3 py-2 text-xs text-ink-100/50">
          {busy ? "Loading Aiko's room..." : "World snapshot not available."}
        </p>
        {error ? (
          <div className="rounded-md border border-rose-400/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        ) : null}
      </Section>
    );
  }

  const { state, locations: allLocations, items: allItems } = world;
  const scenes = world.scenes ?? [];
  const currentScene =
    scenes.find((s) => s.id === state.scene_id) ?? null;
  const viewing =
    scenes.find((s) => s.id === viewingSceneId) ?? scenes[0] ?? null;
  const locations = allLocations.filter(
    (l) => viewing == null || l.scene_id === viewing.id,
  );
  const herLocations = allLocations.filter(
    (l) => state.scene_id == null || l.scene_id === state.scene_id,
  );
  const currentLocation =
    allLocations.find((l) => l.id === state.location_id) ?? null;
  const itemsByLocation = new Map<number | null, WorldItem[]>();
  for (const item of allItems) {
    const arr = itemsByLocation.get(item.location_id) ?? [];
    arr.push(item);
    itemsByLocation.set(item.location_id, arr);
  }
  for (const arr of itemsByLocation.values()) {
    arr.sort((a, b) => a.name.localeCompare(b.name));
  }
  const carriedItems =
    viewing != null && viewing.id === state.scene_id
      ? (itemsByLocation.get(null) ?? []).filter((item) =>
          isWorldPortableKind(item.kind),
        )
      : [];
  const sceneItemCount = locations.reduce(
    (n, loc) => n + (itemsByLocation.get(loc.id)?.length ?? 0),
    carriedItems.length,
  );
  const canAddLocations = viewing != null && viewing.origin !== "builtin";

  return (
    <div className="space-y-4">
      {error ? <p role="alert" className="text-xs text-rose-200">{error}</p> : null}
      <SettingsSections area="World" sections={[
        { id: "overview", label: "Overview", content: (<><Section title="Right now">
        <p className="text-xs text-ink-100/70">
          Aiko is{" "}
          <span className="font-medium text-ink-100">
            {currentScene && currentScene.origin !== "builtin"
              ? `in ${currentScene.name}`
              : currentLocation
                ? `at ${currentLocation.name}`
                : "somewhere in her room"}
            {currentScene &&
            currentScene.origin !== "builtin" &&
            currentLocation
              ? `, at ${currentLocation.name}`
              : ""}
          </span>
          ,{" "}
          <span className="font-medium text-ink-100">
            {(state.posture || "sitting").replace("_", " ")}
          </span>
          ,{" "}
          <span className="font-medium text-ink-100">
            {(state.activity || "idle").replace("_", " ")}
          </span>
          .
        </p>
        {sleep && sleep.status !== "awake" ? (
          <p className="rounded-md border border-indigo-300/15 bg-indigo-400/5 px-3 py-2 text-[11px] text-indigo-100/70">
            Sleep: <span className="font-medium">{sleep.status.replace("_", " ")}</span>
            {sleep.sleep_kind ? ` · ${sleep.sleep_kind}` : ""}
            {sleep.duration_seconds > 0
              ? ` · ${Math.round(sleep.duration_seconds / 60)} min`
              : ""}
            {sleep.interruption_count > 0
              ? ` · ${sleep.interruption_count} interruption${sleep.interruption_count === 1 ? "" : "s"}`
              : ""}
            {sleep.reason_text || sleep.reason_code
              ? ` · ${sleep.reason_text || sleep.reason_code.replaceAll("_", " ")}`
              : ""}
          </p>
        ) : null}
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1 text-[11px] text-ink-100/60">
            <span>Where:</span>
            <select
              value={state.location_id ?? ""}
              disabled={sleep?.status === "asleep"}
              onChange={(e) =>
                onPatchState({
                  location_id: e.target.value ? Number(e.target.value) : null,
                })
              }
              className="rounded border border-white/10 bg-black/30 px-2 py-1 text-[11px] text-ink-100/80"
            >
              <option value="">(nowhere)</option>
              {herLocations.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-1 text-[11px] text-ink-100/60">
            <span>Posture:</span>
            <select
              value={state.posture}
              disabled={sleep?.status === "asleep"}
              onChange={(e) => onPatchState({ posture: e.target.value })}
              className="rounded border border-white/10 bg-black/30 px-2 py-1 text-[11px] text-ink-100/80"
            >
              {WORLD_POSTURES.map((p: WorldPosture) => (
                <option key={p} value={p}>
                  {p.replace("_", " ")}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-1 text-[11px] text-ink-100/60">
            <span>Activity:</span>
            <select
              value={state.activity}
              disabled={sleep?.status === "asleep"}
              onChange={(e) => {
                if (e.target.value === "reading") setActivityChoice("read_passage");
                else { setActivityChoice(null); onPatchState({ activity: e.target.value }); }
              }}
              className="rounded border border-white/10 bg-black/30 px-2 py-1 text-[11px] text-ink-100/80"
            >
              {state.activity && !WORLD_ACTIVITIES.some((a) => a === state.activity) &&
                <option value={state.activity}>{state.activity.replaceAll("_", " ")}</option>}
              {WORLD_ACTIVITIES.map((a: WorldActivity) => (
                <option key={a} value={a}>
                  {a.replace("_", " ")}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={onRefresh}
            disabled={busy}
            className="ml-auto rounded border border-white/10 px-2 py-0.5 text-[11px] text-ink-100/60 hover:border-ink-400 hover:text-ink-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? "..." : "Refresh"}
          </button>
        </div>
        {state.activity === "reading" && !activityChoice && <button type="button"
          disabled={sleep?.status === "asleep"} onClick={() => setActivityChoice("read_passage")}>Read another passage</button>}
        {activityChoice === "read_passage" && <RoomActivityChoices action={activityChoice}
          onClose={() => setActivityChoice(null)} />}
        {state.mood_note ? (
          <p className="text-[11px] italic text-ink-100/50">
            "{state.mood_note}"
          </p>
        ) : null}
      </Section><Section title="Scenes">
        <p className="text-[11px] text-ink-100/50">
          Her apartment and garden stay as they are. Create another scene
          (your room, a café) to place objects there and invite her over.
        </p>
        <WorldSceneBar
          scenes={scenes}
          viewingSceneId={viewing?.id ?? null}
          currentSceneId={state.scene_id ?? null}
          busy={busy}
          newOpen={newSceneOpen}
          setNewOpen={setNewSceneOpen}
          newDraft={newSceneDraft}
          setNewDraft={setNewSceneDraft}
          onSelect={(id) => setViewingSceneId(id)}
          onAdd={onAddScene}
          onTravel={onTravelToScene}
          onDelete={onDeleteScene}
          onRename={onSaveSceneEdit}
        />
      </Section></>) },
        { id: "idle-life", label: "Idle life", content: <WorldIdleLife items={allItems} /> },
        { id: "items", label: "Belongings", content: (<><Section title="Give Aiko something">
        <p className="text-[11px] text-ink-100/50">
          Drops an item into the scene you're viewing, attributed to you.
          Aiko notices on her next reply — no proactive ping.
        </p>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy || sleep?.status === "asleep"}
            onClick={() => setActivityChoice("prepare_drink")}>Make tea</button>
          {quickGivePresets.map((preset) => (
            <button
              key={preset.label}
              type="button"
              onClick={() => {
                setGiveDraft(preset.draft);
                setGiveOpen(true);
              }}
              disabled={busy}
              className="rounded border border-emerald-400/30 bg-emerald-500/5 px-3 py-1 text-xs text-emerald-100 hover:border-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {preset.label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setGiveOpen(!giveOpen)}
            className="ml-auto rounded border border-white/10 px-3 py-1 text-xs text-ink-100/70 hover:border-emerald-400/60 hover:text-emerald-100"
          >
            {giveOpen ? "Cancel" : "Custom..."}
          </button>
        </div>
        {activityChoice === "prepare_drink" && <RoomActivityChoices action={activityChoice}
          onClose={() => setActivityChoice(null)} />}
        {giveOpen ? (
          <div className="space-y-2 rounded-md border border-emerald-400/30 bg-emerald-500/5 p-3">
            <label className="block text-[11px] text-ink-100/60">
              <span>Name</span>
              <input
                value={giveDraft.name}
                onChange={(e) =>
                  setGiveDraft({ ...giveDraft, name: e.target.value })
                }
                placeholder="e.g. cookies"
                className="mt-1 w-full rounded border border-white/10 bg-black/30 px-2 py-1 text-xs text-ink-100"
              />
            </label>
            <label className="block text-[11px] text-ink-100/60">
              <span>Description (optional)</span>
              <input
                value={giveDraft.description}
                onChange={(e) =>
                  setGiveDraft({
                    ...giveDraft,
                    description: e.target.value,
                  })
                }
                placeholder="a fresh, warm chocolate-chip cookie"
                className="mt-1 w-full rounded border border-white/10 bg-black/30 px-2 py-1 text-xs text-ink-100"
              />
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex items-center gap-1 text-[11px] text-ink-100/60">
                <span>Kind:</span>
                <select
                  value={giveDraft.kind}
                  onChange={(e) =>
                    setGiveDraft({ ...giveDraft, kind: e.target.value })
                  }
                  className="rounded border border-white/10 bg-black/30 px-2 py-1 text-[11px] text-ink-100/80"
                >
                  {WORLD_KINDS.map((k) => (
                    <option key={k} value={k}>
                      {k.replace(/_/g, " ")}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex items-center gap-1 text-[11px] text-ink-100/60">
                <span>Quantity:</span>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={giveDraft.quantity}
                  onChange={(e) =>
                    setGiveDraft({
                      ...giveDraft,
                      quantity: Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                  className="w-14 rounded border border-white/10 bg-black/30 px-2 py-1 text-[11px] text-ink-100/80"
                />
              </label>
              <CheckboxField
                className="gap-1 text-[11px] text-ink-100/60"
                checked={giveDraft.consumable}
                onChange={(checked) =>
                  setGiveDraft({ ...giveDraft, consumable: checked })
                }
              >
                <span>Consumable</span>
              </CheckboxField>
              <label className="flex items-center gap-1 text-[11px] text-ink-100/60">
                <span>Where:</span>
                <select
                  value={giveDraft.location_id ?? ""}
                  onChange={(e) =>
                    setGiveDraft({
                      ...giveDraft,
                      location_id: e.target.value
                        ? Number(e.target.value)
                        : null,
                    })
                  }
                  className="rounded border border-white/10 bg-black/30 px-2 py-1 text-[11px] text-ink-100/80"
                >
                  <option value="">
                    {locations.find((l) => l.slug === "kitchenette")
                      ? "kitchenette (default)"
                      : locations[0]
                        ? `${locations[0].name} (default)`
                        : "carried"}
                  </option>
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="flex justify-end">
              <button
                type="button"
                onClick={onGiveItem}
                disabled={busy || !giveDraft.name.trim()}
                className="rounded border border-emerald-400/40 bg-emerald-500/10 px-3 py-1 text-[11px] text-emerald-100 hover:border-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Give
              </button>
            </div>
          </div>
        ) : null}
      </Section>
      {locations.filter(loc => loc.slug === "bookshelf").map(loc => (
        <Section key={loc.id} title="Reading"><BookImport shelf={loc.id} /></Section>
      ))}
      <Section title="Items">
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={() => setItemsOpen(!itemsOpen)}
            className="text-[11px] text-ink-100/60 hover:text-ink-100"
          >
            {itemsOpen ? "▾ collapse" : "▸ expand"}
          </button>
          <span className="text-[11px] text-ink-100/40">
            {sceneItemCount} item{sceneItemCount === 1 ? "" : "s"}
          </span>
        </div>
        {itemsOpen ? (
          <div className="space-y-3">
            {locations.map((loc) => {
              const here = itemsByLocation.get(loc.id) ?? [];
              if (here.length === 0) return null;
              return (
                <div key={loc.id} className="space-y-1">
                  <div className="text-[10px] uppercase tracking-wide text-ink-100/40">
                    {loc.name}
                  </div>
                  <ul className="space-y-1">
                    {here.map((item) => (
                      <ItemRow
                        key={item.id}
                        item={item}
                        locations={locations}
                        editing={editingItemId === item.id}
                        draft={itemDraft}
                        setDraft={setItemDraft}
                        onStartEdit={() => {
                          setEditingItemId(item.id);
                          setItemDraft({
                            name: item.name,
                            description: item.description,
                            kind: item.kind,
                            location_id: item.location_id,
                            quantity: item.quantity,
                          });
                        }}
                        onCancelEdit={() => setEditingItemId(null)}
                        onSave={() => onSaveItemEdit(item)}
                        onDelete={() => onDeleteItem(item)}
                        onConsume={() => onConsumeItem(item)}
                        busy={busy}
                      />
                    ))}
                  </ul>
                </div>
              );
            })}
            {carriedItems.length > 0 ? (
              <div className="space-y-1">
                <div className="text-[10px] uppercase tracking-wide text-ink-100/40">
                  carrying
                </div>
                <ul className="space-y-1">
                  {carriedItems.map((item) => (
                    <ItemRow
                      key={item.id}
                      item={item}
                      locations={locations}
                      editing={editingItemId === item.id}
                      draft={itemDraft}
                      setDraft={setItemDraft}
                      onStartEdit={() => {
                        setEditingItemId(item.id);
                        setItemDraft({
                          name: item.name,
                          description: item.description,
                          kind: item.kind,
                          location_id: item.location_id,
                          quantity: item.quantity,
                        });
                      }}
                      onCancelEdit={() => setEditingItemId(null)}
                      onSave={() => onSaveItemEdit(item)}
                      onDelete={() => onDeleteItem(item)}
                      onConsume={() => onConsumeItem(item)}
                      busy={busy}
                    />
                  ))}
                </ul>
              </div>
            ) : null}
            {sceneItemCount === 0 ? (
              <p className="text-xs text-ink-100/50">
                Nothing in this scene yet.
              </p>
            ) : null}
          </div>
        ) : null}
      </Section></>) },
        { id: "home", label: "Home shop", content: (<><SharedTable collection /><WorldHousehold world={world} /></>) },
        { id: "apartment", label: "Apartment", content: (<ApartmentPanel world={world} />) },
        { id: "rhythm", label: "Rhythm", content: (<>{companion ? <><Section title="Sleep rhythm">
          <p className="text-[11px] text-ink-100/50">
            Sleep follows her persistent energy and body clock. A message can
            interrupt her without automatically waking her.
          </p>
          <Toggle
            checked={companion.sleep_enabled}
            onChange={(checked) => onPatchCompanion({ sleep_enabled: checked })}
          >
            Enable sleep continuity
          </Toggle>
          <Toggle
            checked={companion.sleep_naps_enabled}
            disabled={!companion.sleep_enabled}
            onChange={(checked) =>
              onPatchCompanion({ sleep_naps_enabled: checked })
            }
          >
            Allow afternoon naps
          </Toggle>
        </Section><Section title="Proactive room notices">
          <p className="text-[11px] text-ink-100/50">
            When on, Aiko occasionally reaches out about her room — when
            you've left her something, or after a long quiet stretch.
            Cooldown keeps it subtle, not chatty.
          </p>
          <Toggle
            checked={companion.world_notice_enabled}
            onChange={(checked) =>
              onPatchCompanion({ world_notice_enabled: checked })
            }
          >
            Enable proactive room / gift notices
          </Toggle>
          <label className="flex items-center justify-between gap-2 rounded-md bg-white/[0.02] px-3 py-1.5 text-[11px] text-ink-100/60">
            <span>Cooldown (s)</span>
            <input
              type="number"
              min={0}
              step={60}
              value={companion.world_notice_cooldown_seconds}
              disabled={!companion.world_notice_enabled}
              onChange={(e) =>
                onPatchCompanion({
                  world_notice_cooldown_seconds: Math.max(
                    0,
                    Number(e.target.value) || 0,
                  ),
                })
              }
              className="w-20 rounded border border-white/10 bg-black/30 px-2 py-1 text-right text-ink-100/80 disabled:opacity-40"
            />
          </label>
        </Section><Section title="Companion feel">
          <label className="flex flex-col gap-1 text-[11px] text-ink-100/60">
            <span>
              Ambient grounding line — how Aiko's surroundings / mood are
              woven into her prompt.
            </span>
            <select
              value={companion.grounding_line_mode}
              onChange={(e) =>
                onPatchCompanion({
                  grounding_line_mode: e.target.value as GroundingLineMode,
                })
              }
              className="rounded border border-white/10 bg-black/30 px-2 py-1 text-[11px] text-ink-100/80"
            >
              <option value="off">off — granular blocks (default)</option>
              <option value="replace">replace — one fused line</option>
              <option value="split">split — fuse situational only</option>
            </select>
          </label>
        </Section></> : <p>Companion settings are unavailable.</p>}</>) },
        { id: "weather", label: "Weather", content: (<WeatherSection weather={weather} onPatch={onPatchWeather} />) },
        { id: "places", label: "Places", content: (<><Section title="Locations">
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={() => setLocationsOpen(!locationsOpen)}
            className="text-[11px] text-ink-100/60 hover:text-ink-100"
          >
            {locationsOpen ? "▾ collapse" : "▸ expand"}
          </button>
          {canAddLocations ? (
            <button
              type="button"
              onClick={() => setNewLocationOpen(!newLocationOpen)}
              className="rounded border border-white/10 px-2 py-0.5 text-[11px] text-ink-100/70 hover:border-emerald-400/60 hover:text-emerald-100"
            >
              {newLocationOpen ? "Cancel" : "+ Add"}
            </button>
          ) : (
            <span className="text-[11px] text-ink-100/40">
              spots are fixed here
            </span>
          )}
        </div>
        {canAddLocations && newLocationOpen ? (
          <div className="space-y-2 rounded-md border border-emerald-400/30 bg-emerald-500/5 p-3">
            <input
              value={newLocationDraft.name}
              onChange={(e) =>
                setNewLocationDraft({
                  ...newLocationDraft,
                  name: e.target.value,
                })
              }
              placeholder="Location name (e.g. 'the balcony')"
              className="w-full rounded border border-white/10 bg-black/30 px-2 py-1 text-xs text-ink-100"
            />
            <input
              value={newLocationDraft.description}
              onChange={(e) =>
                setNewLocationDraft({
                  ...newLocationDraft,
                  description: e.target.value,
                })
              }
              placeholder="Description (optional)"
              className="w-full rounded border border-white/10 bg-black/30 px-2 py-1 text-xs text-ink-100"
            />
            <div className="flex justify-end">
              <button
                type="button"
                onClick={onAddLocation}
                disabled={busy || !newLocationDraft.name.trim()}
                className="rounded border border-emerald-400/40 bg-emerald-500/10 px-3 py-1 text-[11px] text-emerald-100 hover:border-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Add
              </button>
            </div>
          </div>
        ) : null}
        {locationsOpen ? (
          <ul className="space-y-1.5">
            {locations.map((loc) => (
              <li
                key={loc.id}
                className="rounded-md border border-white/5 bg-white/[0.03] px-3 py-2 text-xs"
              >
                {editingLocationId === loc.id ? (
                  <div className="space-y-2">
                    <input
                      value={locationDraft.name}
                      onChange={(e) =>
                        setLocationDraft({
                          ...locationDraft,
                          name: e.target.value,
                        })
                      }
                      className="w-full rounded border border-white/10 bg-black/30 px-2 py-1 text-xs text-ink-100"
                    />
                    <input
                      value={locationDraft.description}
                      onChange={(e) =>
                        setLocationDraft({
                          ...locationDraft,
                          description: e.target.value,
                        })
                      }
                      className="w-full rounded border border-white/10 bg-black/30 px-2 py-1 text-xs text-ink-100"
                    />
                    <div className="flex justify-end gap-1">
                      <button
                        type="button"
                        onClick={() => setEditingLocationId(null)}
                        className="rounded border border-white/10 px-2 py-0.5 text-[11px] text-ink-100/60 hover:border-white/30"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={() => onSaveLocationEdit(loc)}
                        disabled={busy || !locationDraft.name.trim()}
                        className="rounded border border-ink-400/40 bg-ink-500/20 px-2 py-0.5 text-[11px] text-ink-100 hover:border-ink-400 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        Save
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="font-medium text-ink-100/90">
                        {loc.name}
                      </div>
                      {loc.description ? (
                        <div className="text-[11px] text-ink-100/50">
                          {loc.description}
                        </div>
                      ) : null}
                    </div>
                    <div className="flex shrink-0 gap-1">
                      {loc.locked ? (
                        <span className="text-[10px] uppercase tracking-wide text-ink-100/35">
                          seeded
                        </span>
                      ) : (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingLocationId(loc.id);
                              setLocationDraft({
                                name: loc.name,
                                description: loc.description,
                              });
                            }}
                            className="rounded border border-white/10 px-2 py-0.5 text-[11px] text-ink-100/60 hover:border-ink-400 hover:text-ink-100"
                          >
                            edit
                          </button>
                          <button
                            type="button"
                            onClick={() => onDeleteLocation(loc)}
                            className="rounded border border-white/10 px-2 py-0.5 text-[11px] text-ink-100/60 hover:border-rose-400/60 hover:text-rose-200"
                          >
                            delete
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                )}
              </li>
            ))}
            {locations.length === 0 ? (
              <p className="text-xs text-ink-100/50">No locations yet.</p>
            ) : null}
          </ul>
        ) : null}
      </Section><Section title="Reset">
        <button
          type="button"
          onClick={onReseedWorld}
          disabled={busy}
          className="rounded border border-rose-400/30 bg-rose-500/5 px-3 py-1 text-xs text-rose-200 hover:border-rose-400 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Reset to default apartment
        </button>
        <p className="text-[10px] text-ink-100/40">
          Wipes objects and seeded spots in her apartment, then re-seeds the
          cozy default. Scenes you created are kept. Memories are not
          affected.
        </p>
      </Section></>) },
      ]} />
    </div>
  );
}
