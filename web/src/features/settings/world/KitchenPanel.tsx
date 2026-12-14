import { RoomSurfaces, type RoomProps } from "./RoomSurfaces";
type Kitchen = {
  pots: number;
  noticed_at?: string;
  renovation: boolean;
  counter_used_at?: string;
  surfaces: Record<string, { name: string; capacity: number }>;
};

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

export function KitchenPanel(props: RoomProps) {
  const { world } = props;
  const sink = world.items.find(i => i.slug === "kitchen_sink" && i.state.kitchen_fixture);
  const kitchen = sink?.state.home_kitchen as Kitchen | undefined;
  if (!sink || !kitchen?.surfaces) return null;
  const cupboard = world.items.find(i => i.slug === "kitchen_cupboard" && i.state.kitchen_fixture);
  const open = (cupboard?.state.box as { open?: boolean })?.open;
  const plants = world.items.filter(i => {
    const ref = i.state.display as { anchor_id: number; surface: string } | undefined;
    return i.kind === "plant" && i.location_id === sink.location_id &&
      ref?.anchor_id === sink.id && ref.surface === "windowsill";
  });
  return <section className="min-w-0 overflow-hidden rounded-xl border border-emerald-200/20 bg-emerald-200/[0.03]"
    aria-label="Kitchen">
    <div className="flex items-center gap-3 bg-gradient-to-br from-teal-300/10 to-transparent p-3">
      <SinkWindow plants={plants.length} />
      <div className="min-w-0 space-y-1">
        <h3 className="text-sm font-semibold text-emerald-100">Kitchen</h3>
        <p>Window above the sink</p>
        <p className="text-ink-100/60">{kitchen.pots} empty {kitchen.pots === 1 ? "pot" : "pots"}
          {cupboard && (open ? " · Cupboard open" : " · Cupboard closed")}</p>
        {kitchen.renovation && <p className="text-emerald-200/80">
          {kitchen.noticed_at ? "Aiko noticed the renovation" : "Aiko hasn’t noticed yet"}</p>}
      </div>
    </div>
    <RoomSurfaces {...props} fixture={sink} surfaces={kitchen.surfaces} kitchen />
  </section>;
}
