import { useState } from "react";
import type { WorldItem } from "../../../types";
import { KitchenPanel } from "./KitchenPanel";
import { RoomSurfaces, type RoomProps } from "./RoomSurfaces";

type Area = { label: string; slug: string; renovation?: boolean; noticed_at?: string };
type Paper = { title: string; place: string; revision: number };
const order = ["beanbag", "bookshelf", "desk", "window_seat", "bed", "kitchenette",
  "garden", "garden_bench", "bathroom", "mirror_corner", "entrance"];

function area(item: WorldItem): Area | undefined {
  if (item.state.kitchen_fixture && item.state.home_kitchen)
    return { label: "Kitchen", slug: "kitchenette", ...item.state.home_kitchen };
  return item.state.home_area as Area | undefined;
}

function ReadingCorner({ bag, lit }: { bag: boolean; lit: boolean }) {
  return <svg viewBox="0 0 124 98" width="104" className="shrink-0" aria-hidden="true">
    <g strokeLinecap="round" strokeLinejoin="round">
      <path d="M5 85H120" stroke="#90b5ad" />
      {lit && <path d="M77 28L38 85H120L103 28Z" fill="#ffce7e" opacity=".14" />}
      <path d="M91 80V22M79 83H102" stroke="#baa68a" strokeWidth="4" />
      <path d="M80 10H101L108 32H73Z" fill={lit ? "#ffd498" : "#b8b2a1"} />
      <path d="M6 10Q28 39 61 11" fill="none" stroke="#7ca39d" />
      {[11, 24, 39, 54].map((x, i) =>
        <circle key={x} cx={x} cy={[16, 24, 26, 19][i]} r="2.6" fill="#eac493" />)}
      {bag && <>
        <path d="M8 75Q7 60 24 41Q38 25 49 45Q52 53 67 56Q87 59 81 78Q73 87 30 84Q10 85 8 75" fill="#679e91" />
        <path d="M13 68Q30 46 53 59Q63 65 75 62Q85 69 78 78Q63 85 45 83Q10 84 13 68" fill="#89b8a7" />
        <path d="M42 43Q29 47 28 59M46 64Q61 74 75 68" fill="none" stroke="#48766f" strokeWidth="2" />
      </>}
      <path d="M89 61V84M114 61V84" stroke="#c38a69" strokeWidth="4" />
      <rect x="83" y="55" width="36" height="7" rx="3" fill="#e1ae88" />
    </g>
  </svg>;
}

function detail(item: WorldItem) {
  const { state, slug, name } = item;
  if (state.seat || (item.kind === "furniture" && /armchair/i.test(name))) return name;
  if (slug === "shared_keepsake_box" && item.given_by === "household") return name;
  if (state.home_fixture && state.box)
    return name + ((state.box as { open?: boolean }).open ? " open" : " closed");
  if (state.home_stretch_mat)
    return name + ((state.home_stretch_mat as { rolled?: boolean }).rolled ? " rolled up" : " unrolled");
  if (slug === "nightstand" && state.bedding_at) return state.made ? "Bed made" : "Duvet turned down";
  if (state.setting && !state.display) return name + " " + String(state.setting);
  if (slug === "reading_lamp" || slug === "bedside_lamp") return name + " off";
  return undefined;
}

export function ApartmentRooms(props: RoomProps) {
  const [picked, setPicked] = useState("beanbag");
  const { items } = props.world;
  const rooms = items.flatMap(anchor => {
    const info = area(anchor);
    return info ? [{ info, anchor }] : [];
  }).sort((a, b) => order.indexOf(a.info.slug) - order.indexOf(b.info.slug));
  const active = rooms.find(r => r.info.slug === picked) ?? rooms[0];
  if (!active) return null;
  const { anchor, info } = active;
  const local = items.filter(i => i.location_id === anchor.location_id);
  const papers = anchor.state.studio_papers as Paper[] | undefined;
  const kitchen = info.slug === "kitchenette";
  const fixtures = local.filter(i => i.state.home_surfaces);
  return <div className="min-w-0 space-y-3">
    {rooms.length > 1 && <div role="group" aria-label="Apartment rooms"
      className="grid gap-1.5 [grid-template-columns:repeat(auto-fit,minmax(7.5rem,1fr))]">
      {rooms.map(({ info: room }) => <button key={room.slug} type="button"
        onClick={() => setPicked(room.slug)} aria-pressed={room.slug === info.slug}
        className="rounded-lg border border-white/10 px-2 py-2 text-left hover:bg-white/5 aria-pressed:border-emerald-200/50 aria-pressed:bg-emerald-200/10 aria-pressed:text-emerald-100">
        {room.label}
      </button>)}
    </div>}
    {kitchen && <KitchenPanel {...props} />}
    {(!kitchen || fixtures.length > 0) && <section key={anchor.id} aria-label={kitchen ? "Harvest basket" : info.label}
      className="min-w-0 overflow-hidden rounded-xl border border-emerald-200/20 bg-emerald-200/[0.03]">
      {!kitchen && <div className="flex items-center gap-3 bg-gradient-to-br from-teal-300/10 to-transparent p-3">
        {info.slug === "beanbag" && <ReadingCorner bag={local.some(i => i.slug === "reading_beanbag")}
          lit={local.some(i => i.slug === "reading_lamp" && ["dim", "bright"].includes(String(i.state.setting)))} />}
        <div className="min-w-0 space-y-1 break-words">
          <h3 className="text-sm font-semibold text-emerald-100">{info.label}</h3>
          <p className="first-letter:uppercase">{local.map(detail).filter(Boolean).join(" · ")}</p>
          {info.renovation && <p className="text-emerald-200/80">
            {info.noticed_at ? "Aiko noticed the renovation" : "Aiko hasn’t noticed yet"}</p>}
        </div>
      </div>}
      {papers?.map((paper, i) => <p key={i} className="break-words px-3 py-1">
        {paper.title} · revision {paper.revision} · {paper.place}</p>)}
      {fixtures.map(fixture => <div key={fixture.id}>
        {fixture.id !== anchor.id && <h4 className="px-3 pt-2 font-semibold capitalize">{fixture.name}</h4>}
        <RoomSurfaces {...props} fixture={fixture}
          surfaces={fixture.state.home_surfaces as Record<string, { name: string; capacity: number }>} />
      </div>)}
    </section>}
  </div>;
}
