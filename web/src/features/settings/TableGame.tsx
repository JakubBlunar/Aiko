import { useCallback, useEffect, useState } from "react";
import { api } from "@/api";
import { useAssistantStore } from "@/store";
import type { TableGameAction, TableGameBoard } from "@/types";
import { Section } from "./SettingsSection";

const positions = ["top left", "top middle", "top right", "middle left", "center",
  "middle right", "bottom left", "bottom middle", "bottom right"];
const statuses = {
  idle: "", playing: "Your turn (X).", paused: "Game paused.", user_won: "You won.",
  aiko_won: "Aiko won.", draw: "It's a draw.", resigned: "You resigned.",
};
const control = "rounded border border-white/15 px-3 py-1 text-xs disabled:opacity-40";

export function TableGame() {
  const connected = useAssistantStore(s => s.connection.status === "connected");
  const [board, setBoard] = useState<TableGameBoard | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const receive = useCallback((next: TableGameBoard) => {
    setBoard(old => old && old.version > next.version ? old : next);
    setError("");
  }, []);

  useEffect(() => {
    if (!connected) return;
    let active = true;
    const changed = (event: Event) => receive((event as CustomEvent<TableGameBoard>).detail);
    window.addEventListener("aiko-table-game", changed);
    api.tableGame().then(next => { if (active) receive(next); })
      .catch(() => { if (active) setError("Could not load the board."); });
    return () => { active = false; window.removeEventListener("aiko-table-game", changed); };
  }, [connected, receive, retry]);

  async function act(action: TableGameAction, square?: number) {
    if (!board || !connected || pending) return;
    setPending(true);
    try { receive(await api.playTableGame(board.version, action, square)); }
    catch { setError("Could not confirm the move. Refresh the board to check your place."); }
    finally { setPending(false); }
  }
  const locked = !connected || pending || !board || Boolean(error);
  const underway = board?.status === "playing" || board?.status === "paused";
  return <Section title="Tic-tac-toe">
    {board && board.status !== "idle" && <>
      <p className="text-xs text-ink-100/75" role="status">
        {board.last_aiko !== null && `Aiko played O at ${positions[board.last_aiko]}. `}
        {statuses[board.status]}
      </p>
      <div role="group" aria-label="Tic-tac-toe board" className="grid w-fit grid-cols-3 gap-1">
        {Array.from(board.cells, (mark, i) => <button key={i} type="button"
          aria-label={`${positions[i]}, ${mark === "." ? "empty" : mark}`}
          disabled={locked || board.status !== "playing" || mark !== "."}
          className="h-11 w-11 rounded border border-white/15 bg-white/5 text-lg enabled:hover:bg-white/15"
          onClick={() => void act("move", i)}>{mark === "." ? "" : mark}</button>)}
      </div>
    </>}
    <div className="flex flex-wrap gap-2">
      {underway && <>
        <button type="button" className={control} disabled={locked}
          onClick={() => void act(board.status === "paused" ? "resume" : "pause")}>
          {board.status === "paused" ? "Resume" : "Pause"}</button>
        <button type="button" className={control} disabled={locked}
          onClick={() => void act("resign")}>Resign</button>
      </>}
      {!underway && <button type="button" className={control} disabled={locked}
        onClick={() => void act("new")}>
        {board && board.status !== "idle" ? "Play again" : "Play with Aiko"}</button>}
    </div>
    {error && <p role="alert" className="text-xs">{error}{" "}
      <button type="button" disabled={!connected} className={control}
        onClick={() => setRetry(n => n + 1)}>Refresh board</button></p>}
  </Section>;
}
