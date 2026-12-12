import { useSyncExternalStore } from "react";
import { installState, requestWebInstall, subscribeToInstall } from "./webInstall";

export function WebInstallOffer() {
  const state = useSyncExternalStore(subscribeToInstall, installState, () => "hidden" as const);
  if (state === "hidden") return null;
  if (state === "offered" || state === "prompting") {
    return <button type="button" disabled={state === "prompting"}
      className="rounded-md border border-white/20 px-3 py-2 text-sm text-ink-100"
      onClick={() => void requestWebInstall()}>
      {state === "prompting" ? "Waiting for your browser…" : "Install Aiko"}
    </button>;
  }
  return <p className="text-xs text-ink-100/70">
    {state === "insecure" ? "This page needs HTTPS or localhost to install Aiko."
      : state === "failed" ? "The install prompt could not open. Check your browser’s install menu."
      : "To install Aiko, look for Install or Add to Home Screen in your browser’s menu."}
  </p>;
}
