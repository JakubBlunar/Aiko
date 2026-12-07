import { useEffect, useRef, useState } from "react";
import { api, type WalkthroughAction, type WalkthroughCard } from "@/api";

export function Walkthrough({ session, connected, talking, lastMessage }: {
  session: string; connected: boolean; talking: boolean; lastMessage?: number;
}) {
  const [card, setCard] = useState<WalkthroughCard | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef(0);
  useEffect(() => {
    if (!session || !connected || talking) return;
    function refresh() {
      const seq = ++request.current;
      api.walkthrough(session).then(next => {
        if (request.current === seq) { setCard(next); setError(""); }
      }).catch(() => {
        if (request.current === seq) setError("Could not refresh the current step.");
      });
    }
    refresh();
    const changed = (event: Event) => {
      if ((event as CustomEvent<string>).detail === session) refresh();
    };
    window.addEventListener("aiko-walkthrough", changed);
    return () => { ++request.current; window.removeEventListener("aiko-walkthrough", changed); };
  }, [session, connected, talking, lastMessage]);

  async function navigate(action: WalkthroughAction) {
    if (!card || busy) return;
    const seq = ++request.current;
    setBusy(true);
    try {
      const next = await api.navigateWalkthrough(session, card, action);
      if (request.current === seq) { setCard(next); setError(""); }
    } catch { setError("Could not update your place. Try again."); }
    finally { setBusy(false); }
  }
  if (!card) return null;
  const controls: [WalkthroughAction, string][] = [["back", "Back"], ["again", "Again"],
    ["next", card.step === card.total ? "Finish" : "Next"]];
  if (card.step < card.total) controls.push(["end", "End walkthrough"]);
  return <section aria-label="Walkthrough" className="mx-auto w-full max-w-3xl px-6 py-2 text-sm">
    <div className="rounded-lg border border-white/15 bg-ink-800 p-3">
      <p className="text-xs text-ink-100/65">Step {card.step} of {card.total}</p>
      <p className="my-1 whitespace-pre-wrap">{card.line}</p>
      <div className="flex flex-wrap gap-2">{controls.map(([action, label]) =>
        <button key={action} type="button" className="rounded border border-white/15 px-3 py-1 disabled:opacity-40"
          disabled={!connected || talking || busy || (action === "back" && card.step === 1)}
          onClick={() => void navigate(action)}>{label}</button>)}</div>
      {error && <p role="status">{error}</p>}
    </div>
  </section>;
}
