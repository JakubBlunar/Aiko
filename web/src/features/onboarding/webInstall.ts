import { isTauri } from "@/desktop/runtime";

type InstallState = "hidden" | "insecure" | "manual" | "offered" | "prompting" | "failed";
interface InstallEvent extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let state: InstallState = "hidden";
let offer: InstallEvent | null = null;
const listeners = new Set<() => void>();

function update(next: InstallState) {
  state = next;
  for (const listener of listeners) listener();
}

export function subscribeToInstall(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export const installState = () => state;

// Capture the browser's one-use offer even if Settings opens much later.
export function listenForWebInstall() {
  if (isTauri() || window.matchMedia("(display-mode: standalone)").matches ||
      (navigator as Navigator & { standalone?: boolean }).standalone) return;
  if (!window.isSecureContext) {
    update("insecure");
    return;
  }
  update("manual");
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    offer = event as InstallEvent;
    update("offered");
  });
  window.addEventListener("appinstalled", () => {
    offer = null;
    update("hidden");
  });
}

export async function requestWebInstall() {
  if (!offer) return;
  const pending = offer;
  offer = null;
  update("prompting");
  try {
    await pending.prompt();
    const { outcome } = await pending.userChoice;
    if (state === "prompting") update(outcome === "accepted" ? "hidden" : "manual");
  } catch {
    if (state === "prompting") update("failed");
  }
}
