import { useState } from "react";
import type { api } from "../../../api";
import type { WorldItem, WorldSnapshot } from "../../../types";

type Choice = Awaited<ReturnType<typeof api.apartment>>["surface_choices"][number];
export type RoomProps = {
  world: WorldSnapshot; choices: Choice[]; busy: boolean; onPlace: (token: string) => void;
};
type Surfaces = Record<string, { name?: string; capacity: number }>;

function placement(item: WorldItem, key: "display" | "usual_surface", id: number) {
  const ref = item.state[key] as { anchor_id: number; surface: string } | undefined;
  return ref?.anchor_id === id ? ref.surface : undefined;
}

export function RoomSurfaces({ world, choices, busy, onPlace, fixture, surfaces, kitchen }:
  RoomProps & { fixture: WorldItem; surfaces: Surfaces; kitchen?: boolean }) {
  const [picked, setPicked] = useState("");
  const here = choices.filter(c => c.fixture_id === fixture.id || (kitchen && c.fixture_id == null));
  const label = (spot: string) => (!kitchen && surfaces[spot]?.name) || spot.replace(/_/g, " ");
  const used = (fixture.state.home_kitchen as { counter_used_at?: string })?.counter_used_at;
  const at = (spot: string) => world.items.filter(i => i.location_id === fixture.location_id
    && placement(i, "display", fixture.id) === spot);
  const options = world.items.filter(i => here.some(c => c.item_id === i.id));
  const selected = options.find(i => String(i.id) === picked);
  const moves = here.filter(c => c.item_id === selected?.id);
  const usual = selected && placement(selected, "usual_surface", fixture.id);
  const current = selected && placement(selected, "display", fixture.id);
  const away = world.locations.find(l => l.id === fixture.location_id)?.scene_id !== world.state.scene_id;
  return <>
    <div className="divide-y divide-white/10 px-3">
      {Object.entries(surfaces).map(([key, spec]) => {
        const items = at(key);
        return <div key={key} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2">
          <div className="flex w-32 justify-between gap-1">
            <span className="font-medium capitalize">{label(key)}</span>
            <span className="text-ink-100/60">{items.length}/{spec.capacity}</span>
          </div>
          <div className="min-w-[7rem] flex-1 break-words">
            {!items.length && <span className="text-ink-100/50">Clear</span>}
            {items.map(i => <p key={i.id}>{i.name}
              {(i.state.display as { face_out?: boolean })?.face_out && " · face out"}
              {typeof i.state.setting === "string" && " · " + i.state.setting}
              {i.kind === "plant" && <span className="text-emerald-200/80"> #{i.id} · {String(i.state.stage ?? "potted")}</span>}
              {placement(i, "usual_surface", fixture.id) === key && " · usual spot"}
            </p>)}
            {key === "counter" && used && <p className="text-amber-200/80">Used since last wipe</p>}
          </div>
        </div>;
      })}
    </div>
    <fieldset disabled={busy || away} className="grid min-w-0 gap-2 border-t border-white/10 p-3">
      <label className="grid min-w-0 gap-1">Arrange {kitchen ? "an item" : "items on the " + fixture.name}
        <select className="min-w-0 max-w-full rounded border border-white/15 bg-[#201f2b] p-2 text-ink-100"
          value={selected ? picked : ""} onChange={e => setPicked(e.target.value)}>
          <option value="">Choose an item…</option>
          {options.map(i => <option key={i.id} value={i.id}>{i.name} #{i.id}</option>)}
        </select>
      </label>
      {selected && <p className="break-words">Now at {current ? label(current) :
        world.locations.find(l => l.id === selected.location_id)?.name}</p>}
      <p className="text-ink-100/65">{away ? "Available when Aiko is home." :
        "You can move things without changing where Aiko usually keeps them."}</p>
      {usual && <p>Usual spot · {label(usual)}</p>}
      {moves.some(m => m.needs_pot) && <p className="text-amber-200">This plant will use one empty pot.</p>}
      {selected && <div className="flex flex-wrap gap-2">
        {moves.map(m => <button key={m.token} type="button" onClick={() => onPlace(m.token)}
          className="rounded border border-emerald-200/25 bg-emerald-200/5 px-3 py-2 capitalize text-emerald-100 hover:bg-emerald-200/10 disabled:opacity-40">
          {m.spot === "clear" ? "Take off surface" : label(m.spot)}
        </button>)}
      </div>}
    </fieldset>
  </>;
}
