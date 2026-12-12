import { backendBase } from "./runtime";

const NEEDS_PAIRING = "aiko-pairing-required";
const key = () => `aiko.pairing:${backendBase().http}`;
let volatileGrant = "";

export function webGrant(): string {
  if (typeof window === "undefined") return "";
  try { return window.localStorage.getItem(key()) ?? volatileGrant; }
  catch { return volatileGrant; }
}

export function pairedFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const grant = webGrant();
  if (!grant || typeof window === "undefined") return fetch(input, init);
  const target = new URL(input instanceof Request ? input.url : String(input), window.location.href);
  if (target.origin !== new URL(backendBase().http).origin) return fetch(input, init);
  const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined));
  headers.set("Authorization", `Bearer ${grant}`);
  return fetch(input, { ...init, headers });
}

export function pairedSocket(url: string): WebSocket {
  const grant = webGrant();
  return grant ? new WebSocket(url, ["aiko.paired", grant]) : new WebSocket(url);
}

export async function requiresPairing(): Promise<boolean> {
  const response = await pairedFetch(`${backendBase().http}/api/pairing/status`, { cache: "no-store" });
  if (!response.ok) throw new Error("Could not check the connection to Aiko.");
  const status = await response.json();
  if (status.required === false && webGrant()) {
    volatileGrant = "";
    try { window.localStorage.removeItem(key()); } catch { /* in-memory grant already cleared */ }
  }
  return status.required === true && status.paired !== true;
}

export async function pairDevice(secret: string) {
  const response = await fetch(`${backendBase().http}/api/pairing`, {
    method: "POST", headers: { Authorization: `Bearer ${secret.trim()}` },
    credentials: "same-origin", cache: "no-store",
  });
  if (!response.ok) throw new Error("Pairing failed. Check the key on the computer running Aiko.");
  const { credential } = await response.json();
  if (new URL(backendBase().http).origin !== window.location.origin) {
    // Desktop origins use a scoped web grant because third-party cookies can be blocked.
    volatileGrant = credential;
    try { window.localStorage.setItem(key(), credential); } catch { /* usable in this window */ }
  }
  if (await requiresPairing()) throw new Error("This browser could not save the pairing session.");
}

export function notifyPairingRequired() { window.dispatchEvent(new Event(NEEDS_PAIRING)); }
export function onPairingRequired(callback: () => void) {
  window.addEventListener(NEEDS_PAIRING, callback);
  function updated(e: StorageEvent) { if (e.key === key()) callback(); }
  window.addEventListener("storage", updated);
  return () => {
    window.removeEventListener(NEEDS_PAIRING, callback);
    window.removeEventListener("storage", updated);
  };
}
