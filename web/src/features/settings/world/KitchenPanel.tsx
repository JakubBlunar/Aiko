import { useState } from "react";
import type { api } from "../../../api";
import type { WorldItem, WorldSnapshot } from "../../../types";

type Choice = Awaited<ReturnType<typeof api.apartment>>["surface_choices"][number];
type Kitchen = {
  pots: number;
  noticed_at?: string;
  renovation: boolean;
  counter_used_at?: string;
  surfaces: Record<string, { name: string; capacity: number }>;
};

function placement(item: WorldItem, key: "display" | "usual_surface", id: number) {
  const ref = item.state[key] as { anchor_id: number; surface: string } | undefined;
  return ref?.anchor_id === id ? ref.surface : undefined;
}

function SinkWindow({ plants }: { plants: number }) {
  return <svg viewBox="0 0 124 104" width="100" aria-hidden="true" className="shrink-0">
    <g strokeLinecap="round" strokeLinejoin="round">
      <rect x="14" y="5" width="96" height="58" rx="4" fill="#345461" stroke="#abd2cf" />
      <path d="M17 53 Q43 24 72 43 T107 37 V60 H17Z" fill="#527b73" />
      <circle cx="87" cy="21" r="8" fill="#f3d09c" />
      <path d="M62 7V61M16 33H108" stroke="#abd2cf" strokeWidth="3" />
      {Array.from({ length: plants }, (_, i) =>
        <g key={i} transform={`translate(${[32, 90, 62][i]} 60)`}>
          <path d="M0 -10V-27" stroke="#bfd995" strokeWidth="2" />
          <path d="M0 -14Q-14 -14 -12 -24Q0 -24 0 -14M0 -20Q14 -20 11 -30Q0 -29 0 -20" fill="#b9d995" />
          <path d="M-9 -12H9L6 0H-6Z" fill="#da946f" />
          <path d="M-10 -12H10" stroke="#ffc49a" strokeWidth="3" />
        </g>)}
      <path d="M9 62H115" stroke="#dea87c" strokeWidth="5" />
      <path d="M51 83V74C51 62 68 62 68 76M5 84H119" fill="none" stroke="#a9c5cd" strokeWidth="4" />
      <path d="M31 87H93L89 98H35Z" fill="#7896aa" />
    </g>
  </svg>;
}

export function KitchenPanel({ world, choices, busy, onPlace }: {
  world: WorldSnapshot; choices: Choice[]; busy: boolean; onPlace: (token: string) => void;
}) {
  const [picked, setPicked] = useState("");
  const sink = world.items.find(i => i.slug === "kitchen_sink" && i.state.kitchen_fixture);
  const kitchen = sink?.state.home_kitchen as Kitchen | undefined;
  if (!sink || !kitchen?.surfaces) return null;
  const cupboard = world.items.find(i => i.slug === "kitchen_cupboard" && i.state.kitchen_fixture);
  const open = (cupboard?.state.box as { open?: boolean })?.open;
  const at = (spot: string) => world.items.filter(i => i.location_id === sink.location_id
    && placement(i, "display", sink.id) === spot);
  const options = world.items.filter(i => choices.some(c => c.item_id === i.id));
  const selected = options.find(i => String(i.id) === picked);
  const moves = choices.filter(c => c.item_id === selected?.id);
  const usual = selected && placement(selected, "usual_surface", sink.id);
  const away = world.locations.find(l => l.id === sink.location_id)?.scene_id !== world.state.scene_id;
  return <section className="min-w-0 overflow-hidden rounded-xl border border-emerald-200/20 bg-emerald-200/[0.03]"
    aria-label="Kitchen">
    <div className="flex items-center gap-3 bg-gradient-to-br from-teal-300/10 to-transparent p-3">
      <SinkWindow plants={at("windowsill").filter(i => i.kind === "plant").length} />
      <div className="min-w-0 space-y-1">
        <h3 className="text-sm font-semibold text-emerald-100">Kitchen</h3>
        <p>Window above the sink</p>
        <p className="text-ink-100/60">{kitchen.pots} empty {kitchen.pots === 1 ? "pot" : "pots"}
          {cupboard && (open ? " · Cupboard open" : " · Cupboard closed")}</p>
        {kitchen.renovation && <p className="text-emerald-200/80">
          {kitchen.noticed_at ? "Aiko noticed the renovation" : "Aiko hasn’t noticed yet"}</p>}
      </div>
    </div>
    <div className="divide-y divide-white/10 px-3">
      {Object.entries(kitchen.surfaces).map(([key, spec]) => {
        const items = at(key);
        return <div key={key} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2">
          <div className="flex w-28 justify-between gap-1">
            <span className="font-medium capitalize">{key}</span>
            <span className="text-ink-100/60">{items.length}/{spec.capacity}</span>
          </div>
          <div className="min-w-[7rem] flex-1 break-words">
            {!items.length && <span className="text-ink-100/50">Clear</span>}
            {items.map(i => <p key={i.id}>{i.name}
              {i.kind === "plant" && <span className="text-emerald-200/80"> #{i.id} · {String(i.state.stage ?? "potted")}</span>}
              {placement(i, "usual_surface", sink.id) === key && " · usual spot"}
            </p>)}
            {key === "counter" && kitchen.counter_used_at && <p className="text-amber-200/80">Used since last wipe</p>}
          </div>
        </div>;
      })}
    </div>
    <fieldset disabled={busy || away} className="grid min-w-0 gap-2 border-t border-white/10 p-3">
      <label className="grid min-w-0 gap-1">Arrange an item
        <select className="min-w-0 max-w-full rounded border border-white/15 bg-[#201f2b] p-2 text-ink-100"
          value={selected ? picked : ""} onChange={e => setPicked(e.target.value)}>
          <option value="">Choose an item…</option>
          {options.map(i => <option key={i.id} value={i.id}>{i.name} #{i.id} · {
            placement(i, "display", sink.id) ?? world.locations.find(l => l.id === i.location_id)?.name
          }</option>)}
        </select>
      </label>
      <p className="text-ink-100/65">{away ? "Available when Aiko is home." :
        "You can move things without changing where Aiko usually keeps them."}</p>
      {usual && <p>Usual spot · {usual}</p>}
      {moves.some(m => m.needs_pot) && <p className="text-amber-200">This plant will use one empty pot.</p>}
      {selected && <div className="flex flex-wrap gap-2">
        {moves.map(m => <button key={m.token} type="button" onClick={() => onPlace(m.token)}
          className="rounded border border-emerald-200/25 bg-emerald-200/5 px-3 py-2 capitalize text-emerald-100 hover:bg-emerald-200/10 disabled:opacity-40">
          {m.spot === "clear" ? "Take off surface" : m.spot}
        </button>)}
      </div>}
    </fieldset>
  </section>;
}
