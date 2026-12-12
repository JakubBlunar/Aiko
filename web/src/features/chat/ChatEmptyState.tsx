import { useSyncExternalStore } from "react";
import { isTauri } from "@/desktop/runtime";

function subscribeToNetwork(change: () => void) {
  window.addEventListener("online", change);
  window.addEventListener("offline", change);
  return () => {
    window.removeEventListener("online", change);
    window.removeEventListener("offline", change);
  };
}

export function ChatEmptyState({ booting = false }: { booting?: boolean }) {
  const online = useSyncExternalStore(subscribeToNetwork, () => navigator.onLine, () => true);
  // While the WS hasn't opened yet we show a "still connecting" hint
  // instead of the cheerful greeting. The greeting promises that the
  // user can type and get a reply, which isn't true until the backend
  // answers — see ``useAssistantSocket`` for the matching state.
  if (booting) {
    return (
      <div
        className="mx-auto mt-24 max-w-md text-center"
        role="status"
        aria-live="polite"
      >
        <div
          className="mx-auto mb-4 h-8 w-8 animate-spin rounded-full border-2 border-ink-100/20 border-t-ink-100/70"
          aria-hidden="true"
        />
        <h2 className="text-lg font-semibold text-ink-100">
          {online ? "Connecting to Aiko…" : "This device is offline"}
        </h2>
        <p className="mt-2 text-sm text-ink-100/60">
          {online ? "Trying to reach the computer running Aiko. Chat will open when it answers."
            : "Reconnect to the network to reach Aiko."}
        </p>
      </div>
    );
  }

  return (
    <div className="mx-auto mt-24 max-w-md text-center">
      <div className="text-5xl">🌸</div>
      <h2 className="mt-4 text-lg font-semibold text-ink-100">
        Hi, I'm Aiko.
      </h2>
      <p className="mt-2 text-sm text-ink-100/60">
        I'm here to chat about whatever's on your mind. Random thoughts,
        what you're working on, something you saw earlier today — drop a
        line and I'll pick up the thread.{" "}
        {isTauri() ? "You can use the mic in this desktop window to talk with me."
          : "You can use the mic in this browser to talk with me."}
      </p>
    </div>
  );
}
