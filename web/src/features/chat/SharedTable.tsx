import { useState } from "react";
import { api } from "@/api";
import { useWorldStore } from "@/stores/useWorldStore";
import type { WorldSnapshot } from "@/types";
import { WorldDrink } from "../settings/WorldDrink";

const button = "rounded-lg border border-white/15 bg-white/5 px-3 py-1.5 text-xs hover:bg-white/10 disabled:opacity-40";

export function SharedTable({ collection = false }: { collection?: boolean }) {
  const world = useWorldStore(s => s.world);
  if (!world?.enabled) return null;
  return <TableContents world={world} collection={collection} />;
}

export function TableContents({ world, collection }: { world: WorldSnapshot; collection: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const drinks = world.items.filter(i => i.home_drink?.choices?.take || i.home_drink?.choices?.return)
    .filter(i => world.locations.some(l => l.id === i.location_id && l.scene_id === world.state.scene_id));
  const gifts = (world.shared_gifts ?? []).filter(g => collection || g.status === "offered");
  if (!drinks.length && !gifts.length && !error) return null;
  const respond = async (verb: string, token: string) => {
    setBusy(true);
    setError("");
    const store = useWorldStore.getState();
    try {
      const next = await api.receiveFromAiko(verb, token);
      // A newer WebSocket update may already have arrived.
      if (useWorldStore.getState().world === store.world) store.setWorld(next);
    } catch (cause) {
      setError(String(cause));
      try { store.setWorld(await api.getWorld()); } catch { /* Keep the original error. */ }
    } finally { setBusy(false); }
  };
  const action = (verb: string, token: string | undefined, label: string) => token &&
    <button type="button" className={button} disabled={busy}
      onClick={() => void respond(verb, token)}>{label}</button>;
  const content = <div className="space-y-2 py-2 text-sm" aria-busy={busy}>
    {drinks.map(item => {
      const view = item.home_drink!;
      const choices = view.choices!;
      return <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-amber-100/5 p-3">
        <div><strong>{item.name}</strong>
          {view.handoff === "offered" ? " · For you" : view.handoff === "held" ? " · In your hands" : ""}
          <WorldDrink item={item} />
        </div>
        <div className="flex flex-wrap gap-2">
          {action("take", choices.take, "Take cup")}
          {action("open", choices.open, "Open lid")}
          {action("sip", choices.sip, `Sip ${Math.min(75, view.remaining_ml)} ml`)}
          {view.remaining_ml > 75 && action("finish", choices.finish, "Finish drink")}
          {action("return", choices.return, view.handoff === "offered" ? "No thanks" : "Give back")}
        </div>
      </div>;
    })}
    {gifts.map(gift => {
      if (gift.kind === "note") return (
        <article key={gift.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-amber-100/5 p-3">
          <div className="relative min-w-0 flex-[1_1_15rem] overflow-hidden rounded-lg bg-[#fff4d9] px-4 py-3 text-[#483728] shadow-sm">
            <span aria-hidden className="absolute right-0 top-0 h-4 w-4 bg-[linear-gradient(45deg,#dfc79c_50%,#fffaf0_50%)]" />
            <p className="text-xs text-[#79573e]">From Aiko{gift.spot && <> · Left at {gift.spot}</>}</p>
            <h4 className="my-1 break-words font-semibold">{gift.title}</h4>
            <p className="whitespace-pre-wrap break-words font-serif text-base leading-relaxed">{gift.text}</p>
          </div>
          {gift.status === "offered" && <div className="flex flex-wrap gap-2">
            {action("keep", gift.id, "Keep note")}
            {action("decline", gift.id, "No thanks")}
          </div>}
        </article>
      );
      const url = `/api/world/gifts/${gift.id}/drawing.svg`;
      return <div key={gift.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-white/5 p-3">
        <a href={url} target="_blank" rel="noreferrer">
          <img className="w-32 rounded-md" src={url} alt={gift.title} loading="lazy" />
        </a>
        <div className="min-w-0 flex-1">
          <strong className="break-words">{gift.title}</strong>
          <p className="text-xs text-ink-100/60">{gift.status === "kept" ? "Your copy" : "A drawing from Aiko"}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {gift.status === "offered" ? <>
            {action("keep", gift.id, "Take gift")}
            {action("decline", gift.id, "No thanks")}
          </> : <a className={button} href={url} download={`${gift.title}.svg`}>Save drawing</a>}
        </div>
      </div>;
    })}
    {error && <p role="alert" className="text-xs text-rose-200">{error}</p>}
  </div>;
  if (collection) return <section aria-label="Your drinks and gifts">{content}</section>;
  return <details className="max-h-[36vh] shrink-0 overflow-y-auto border-b border-white/5 px-4">
    <summary className="cursor-pointer py-2 text-xs text-amber-100/90">
      {gifts[0]?.kind === "note" ? "A note from Aiko" : gifts.length ? "A gift from Aiko" : drinks.some(i => i.home_drink?.handoff === "offered")
        ? "A drink for you" : "On the table"} · {drinks.map(i => i.home_drink?.name).join(", ") || gifts[0]?.title}
    </summary>
    {content}
  </details>;
}
