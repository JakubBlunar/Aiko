import { useEffect, useRef } from "react";
import { useAssistantStore } from "@/store";
import { desktop } from "@/desktop/commands";
import { isTauri } from "@/desktop/runtime";
import type { WsClientCommand } from "@/types";

export function useTrayPresence(send: (command: WsClientCommand) => void, main: boolean) {
  const presence = useAssistantStore(s => s.presence);
  const connected = useAssistantStore(s => s.connection.status === "connected");
  const latest = useRef(send);
  latest.current = send;
  useEffect(() => {
    if (!main || !isTauri()) return;
    let stopped = false;
    let unlisten: (() => void) | undefined;
    void import("@tauri-apps/api/event").then(async ({ listen }) => {
      const cleanup = await listen("tray-presence-toggle", () => {
        const state = useAssistantStore.getState();
        if (state.connection.status === "connected" && state.presence) {
          latest.current({ type: "set_presence_away", away: !state.presence.manual_away });
        }
      });
      if (stopped) cleanup(); else unlisten = cleanup;
    }).catch(err => console.warn("[desktop] presence menu unavailable", err));
    return () => { stopped = true; unlisten?.(); };
  }, [main]);
  useEffect(() => {
    if (main && isTauri()) {
      void desktop.setTrayPresence(connected ? presence?.present ?? null : null, !!presence?.manual_away);
    }
  }, [main, connected, presence]);
}
