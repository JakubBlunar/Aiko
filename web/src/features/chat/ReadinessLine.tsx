import { useEffect, useState } from "react";
import { api } from "@/api";
import { useAssistantStore } from "@/store";

export function ReadinessLine({ connected, turnInProgress }: {
  connected: boolean; turnInProgress: boolean;
}) {
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (!connected) {
      setMessage("");
      return;
    }
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      let delay = 30_000;
      try {
        const snapshot = await api.readiness();
        if (!active) return;
        setMessage(snapshot.reasons.join(" "));
        useAssistantStore.getState().setMissingChatModel(snapshot.missing_chat_model);
        if (snapshot.warmup === "running" || snapshot.warmup === "pending") delay = 2_000;
      } catch {
        if (active) setMessage("Runtime status is unavailable.");
      }
      if (active) timer = setTimeout(refresh, delay);
    }
    void refresh();
    return () => { active = false; clearTimeout(timer); };
  }, [connected, turnInProgress]);

  return connected && message ? (
    <div role="status" className="shrink-0 border-b border-white/5 px-4 py-1 text-xs text-amber-100">
      {message}
    </div>
  ) : null;
}
