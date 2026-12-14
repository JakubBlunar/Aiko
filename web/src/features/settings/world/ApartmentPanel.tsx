import { useEffect, useRef, useState } from "react";
import { api } from "../../../api";
import type { WorldSnapshot } from "../../../types";
import { ApartmentRooms } from "./ApartmentRooms";

type View = Awaited<ReturnType<typeof api.apartment>>;
const field = "rounded border border-white/15 bg-ink-950 px-2 py-1 text-ink-100";
const button = "rounded border border-white/20 px-3 py-1 disabled:opacity-40";
const emptyItem = () => ({ kind: "keepsake", name: "", text: "", description: "" });

const loanLabels = { request: "Ask to borrow", offer: "Offer to Aiko", accept: "Accept",
  decline: "Decline", cancel: "Withdraw", return: "Return to Aiko" };

export function DrawingLoans({ loans, canOffer, busy, onAction }: {
  loans: View["loans"]; canOffer: boolean; busy: boolean;
  onAction: (action: string, id?: number, version?: number) => void;
}) {
  if (!loans.length && !canOffer) return null;
  return <fieldset disabled={busy} className="grid gap-2">
    <legend className="font-medium">Drawing loans</legend>
    {loans.map(loan => <div key={loan.id} className="grid gap-1">
      <p>{loan.name} #{loan.id} · {loan.owner === "user" ? "Yours" : "Aiko’s"} · {loan.holder === "user" ? "With you" : "With Aiko"}</p>
      {loan.proposed_by && <p>{loan.proposed_by === "user" ? "You" : "Aiko"} {loan.proposed_by === loan.owner ? "offered to lend it." : "asked to borrow it."}</p>}
      <div className="flex flex-wrap gap-2">{loan.actions.map(action =>
        <button key={action} type="button" className={button}
          aria-label={`${loanLabels[action]} · ${loan.name} #${loan.id}`}
          onClick={() => onAction(action, loan.id, loan.version)}>{loanLabels[action]}</button>)}</div>
    </div>)}
    {canOffer &&
      <button type="button" className={button} onClick={() => onAction("offer_personal_set")}>Offer my pencil set</button>}
  </fieldset>;
}

export function ApartmentPanel({ world }: { world: WorldSnapshot }) {
  const [view, setView] = useState<View | null>(null);
  const [season, setSeason] = useState({ enabled: false, start: "12-01", end: "01-06" });
  const [name, setName] = useState("");
  const [tag, setTag] = useState("");
  const [spot, setSpot] = useState("");
  const [date, setDate] = useState("");
  const [together, setTogether] = useState(false);
  const [tree, setTree] = useState(false);
  const [items, setItems] = useState([emptyItem()]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [placement, setPlacement] = useState(false);
  const request = useRef({ body: "", key: "" });
  const initialized = useRef(false);
  const apartmentId = world.scenes?.find(s => s.origin === "builtin")?.id;
  const spots = world.locations.filter(l => l.scene_id === apartmentId);
  const destination = spot || spots.find(l => l.slug === "entrance")?.id || spots[0]?.id;
  useEffect(() => {
    let active = true;
    api.apartment().then(next => {
      if (active) {
        setView(next);
        if (!initialized.current) { setSeason(next.season); initialized.current = true; }
      }
    }).catch(error => { if (active) setMessage(String(error)); });
    return () => { active = false; };
  }, [world.items, world.state.scene_id]);

  async function save(task: () => Promise<unknown>, feedback: string, nearRooms = false) {
    setBusy(true);
    setPlacement(nearRooms);
    setMessage("");
    try { await task(); setView(await api.apartment()); setMessage(feedback); }
    catch (error) {
      setMessage(String(error));
      try { setView(await api.apartment()); } catch { /* Keep the original error. */ }
    }
    finally { setBusy(false); }
  }
  function prepare() {
    const body = { name, tag, location_id: Number(destination), deliver_on: date,
      together, under_tree: tree, contents: items };
    const serialized = JSON.stringify(body);
    if (request.current.body !== serialized) {
      request.current = { body: serialized, key: crypto.randomUUID() };
    }
    void save(async () => {
      await api.preparePackage({ ...body, request_key: request.current.key });
      setName(""); setItems([emptyItem()]); setTag(""); request.current.body = "";
    }, "Package prepared.");
  }
  function edit(index: number, patch: Partial<ReturnType<typeof emptyItem>>) {
    setItems(rows => rows.map((row, i) => i === index ? { ...row, ...patch } : row));
  }
  return <section className="space-y-5 text-xs text-ink-100/80" aria-label="Apartment">
    <ApartmentRooms world={world} choices={view?.surface_choices ?? []} busy={busy}
      onPlace={token => void save(() => api.arrangeSurface(token), "Placement updated.", true)} />
    {placement && message && <p role="status">{message}</p>}
    {view && <DrawingLoans loans={view.loans ?? []} busy={busy} canOffer={view.can_offer_personal_set}
      onAction={(action, id, version) =>
        void save(() => api.changeDrawingLoan(action, id, version), "Loan updated.")} />}
    <form className="grid gap-2" onSubmit={e => { e.preventDefault(); prepare(); }}>
      <fieldset disabled={busy} className="grid gap-2">
      <h3 className="font-medium">Prepare a wrapped gift</h3>
      <label>Package name <input className={field} required maxLength={100} value={name}
        onChange={e => setName(e.target.value)} /></label>
      <label>Visible tag <input className={field} maxLength={300} value={tag}
        onChange={e => setTag(e.target.value)} /></label>
      <label>Place at <select className={field} value={destination || ""}
        onChange={e => setSpot(e.target.value)}>{spots.map(l =>
          <option key={l.id} value={l.id}>{l.name}</option>)}</select></label>
      <label>Delivery date (empty for now) <input className={field} type="date" value={date}
        onChange={e => setDate(e.target.value)} /></label>
      <label><input type="checkbox" checked={tree} onChange={e => setTree(e.target.checked)} />
        {" "}Under the Christmas tree when available</label>
      <label><input type="checkbox" checked={together} onChange={e => setTogether(e.target.checked)} />
        {" "}Save the first opening for a conversation together</label>
      {items.map((item, index) => <fieldset key={index} className="grid gap-2 rounded border border-white/10 p-2">
        <legend>Private item {index + 1}</legend>
        <label>Type <select className={field} value={item.kind}
          onChange={e => edit(index, { kind: e.target.value, text: "" })}>
          <option value="keepsake">Keepsake</option><option value="card">Card</option>
          <option value="soft_furnishing">Soft furnishing</option><option value="toy">Toy</option>
        </select></label>
        <label>Name <input className={field} required maxLength={100} value={item.name}
          onChange={e => edit(index, { name: e.target.value })} /></label>
        <label>Description <input className={field} maxLength={500} value={item.description}
          onChange={e => edit(index, { description: e.target.value })} /></label>
        {item.kind === "card" && <label>Card text <textarea className={field} required
          maxLength={4000} value={item.text} onChange={e => edit(index, { text: e.target.value })} /></label>}
        {items.length > 1 && <button className={button} type="button"
          onClick={() => setItems(rows => rows.filter((_, i) => i !== index))}>Remove item</button>}
      </fieldset>)}
      <div className="flex gap-2"><button type="button" className={button} disabled={items.length >= 8}
        onClick={() => setItems(rows => [...rows, emptyItem()])}>Add item</button>
        <button className={button} disabled={busy || !spots.length}>Prepare gift</button></div>
      </fieldset>
    </form>
    {view?.packages.map(p => <details key={p.id}><summary>{p.name} · {p.cancelled_at ? "cancelled" :
      p.opened_at ? "opened" : p.delivered_at ? "delivered" : `scheduled for ${p.deliver_on}`}</summary>
      {!p.delivered_at && !p.cancelled_at && <button className={button} type="button" disabled={busy}
        onClick={() => void save(() => api.cancelPackage(p.id), "Delivery cancelled.")}>
        Cancel delivery
      </button>}
      <ul>{p.contents.map((i, index) => <li key={index}>{i.name}{i.text && <p>{i.text}</p>}</li>)}</ul>
    </details>)}
    {view?.boxes.some(b => b.contents.length > 0) && <details>
      <summary>Rearrange closed boxes privately</summary>
      {view.boxes.map(box => box.contents.map(child =>
        <label key={child.id} className="my-2 block">{child.name} in {box.name}{" "}
          <select className={field} disabled={busy} value="" onChange={e => {
            const dest = Number(e.target.value);
            void save(() => api.rearrangeBoxes(box.id, dest, child.id), "Item moved.");
          }}>
            <option value="">Move to…</option>
            {view.boxes.filter(other => other.id !== box.id && other.scene_id === box.scene_id &&
              other.contents.length < 8).map(other =>
              <option key={other.id} value={other.id}>{other.name}</option>)}
          </select>
        </label>))}
    </details>}
    <form className="grid gap-2" onSubmit={e => { e.preventDefault();
      void save(() => api.setApartmentSeason(season), "Season saved."); }}>
      <h3 className="font-medium">Seasonal decorations</h3>
      <label><input type="checkbox" checked={season.enabled}
        onChange={e => setSeason({ ...season, enabled: e.target.checked })} /> Christmas kit</label>
      {(["start", "end"] as const).map(key => <label key={key}>{key === "start" ? "From" : "Through"} (MM-DD){" "}
        <input className={field} required maxLength={5} value={season[key]}
          onChange={e => setSeason({ ...season, [key]: e.target.value })} /></label>)}
      <button className={button} disabled={busy || !view}>Save season</button>
    </form>
    {world.items.filter(i => i.state.kit_piece || (i.state.display &&
      !(i.state.display as { surface?: string }).surface)).map(i => {
      const display = i.state.display as { relation: string; anchor_id: number } | undefined;
      const anchor = display && world.items.find(a => a.id === display.anchor_id);
      return <p key={i.id}>{i.name} · {anchor && display ? `${display.relation} ${anchor.name}` :
        spots.find(l => l.id === i.location_id)?.name}</p>;
    })}
    {message && <p role="status">{message}</p>}
  </section>;
}
