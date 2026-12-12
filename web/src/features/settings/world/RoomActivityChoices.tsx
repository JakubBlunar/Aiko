import { useEffect, useState } from "react";
import { api } from "../../../api";

export type RoomActivity = "read_passage" | "prepare_drink";

export function RoomActivityChoices({ action, onClose }: { action: RoomActivity; onClose: () => void }) {
  const [choices, setChoices] = useState<Awaited<ReturnType<typeof api.roomActivities>>["actions"]>([]);
  const [message, setMessage] = useState("Loading available actions…");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let current = true;
    api.roomActivities().then(({ actions }) => {
      if (!current) return;
      const available = actions.filter((row) => row.action === action);
      setChoices(available);
      setMessage(available.length ? "" : action === "read_passage"
        ? "No book here has an unread supplied passage."
        : "Tea needs a clean empty vessel, tea and a kettle at the station.");
    }).catch((error: Error) => { if (current) setMessage(error.message); });
    return () => { current = false; };
  }, [action]);

  async function perform(token: string) {
    setBusy(true);
    try {
      const receipt = await api.performRoomAction(token);
      setMessage(receipt.summary);
      setChoices([]);
    } catch (error) {
      setMessage(String(error));
      setChoices([]);
    } finally { setBusy(false); }
  }
  return <div className="flex flex-wrap items-center gap-2 text-xs">
    {choices.map((row) => <button key={row.token} disabled={busy} type="button"
      className="rounded border border-white/20 px-2 py-1" onClick={() => void perform(row.token)}>
      {row.item}
    </button>)}
    <span role="status">{message}</span>
    <button type="button" disabled={busy} onClick={onClose}>Close</button>
  </div>;
}
