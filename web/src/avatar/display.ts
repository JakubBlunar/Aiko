import { useSyncExternalStore } from "react";
import type { Seat } from "./catalogue";

const key = "aiko.avatar.renderer.v1";
type Mode = "auto" | "2d" | "3d" | "file";
function preference(): Mode {
  try {
    const value = localStorage.getItem(key);
    return value === "2d" || value === "3d" || value === "file" ? value : "auto";
  } catch {
    return "auto";
  }
}
type Display = {
  mode: Mode;
  revision: number;
  ready: boolean;
  error: string;
  wardrobeNotice?: string;
  available: string[];
  pinned?: Seat;
  reduced: boolean;
};
let state: Display = {
  mode: preference(),
  revision: 0,
  ready: false,
  error: "",
  available: [],
  reduced: false,
};
const listeners = new Set<() => void>();
export const display = () => state;
export function observe(callback: () => void) {
  listeners.add(callback);
  return () => {
    listeners.delete(callback);
  };
}
export function update(change: Partial<Display>) {
  state = { ...state, ...change };
  listeners.forEach((fn) => fn());
}
export const useDisplay = () => useSyncExternalStore(observe, display);

// Imports stay in IndexedDB. The packaged asset uses the normal HTTP cache.
async function bundle(write?: Blob) {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const req = indexedDB.open("aiko-local-rig", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("bundles");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  try {
    return await new Promise<Blob | undefined>((resolve, reject) => {
      const tx = db.transaction("bundles", write ? "readwrite" : "readonly");
      const store = tx.objectStore("bundles");
      if (write) store.put(write, "v1");
      const get = store.get("v1");
      tx.oncomplete = () => resolve(get.result);
      tx.onabort = () => reject(tx.error);
    });
  } finally {
    db.close();
  }
}

export function rigSource(
  manifest: { entry_filename: string; rig_revision?: string },
  mode: Mode,
  preview = false,
) {
  const entry = manifest.entry_filename;
  if (entry && (entry !== "Alexia.model3.json" || mode === "2d")) return "live";
  if (preview) return "preview";
  if (mode === "file") return "file";
  if (manifest.rig_revision) return "bundle";
  return mode === "3d" ? "file" : "live";
}

export function selectRenderer(enabled: boolean, persist = true) {
  setMode(enabled ? "3d" : "2d", persist);
}

function setMode(mode: Mode, persist: boolean) {
  if (persist)
    try {
      localStorage.setItem(key, mode);
    } catch {
      /* session only */
    }
  update({
    mode,
    wardrobeNotice: undefined,
    ready: false,
    error: "",
    available: [],
    revision: state.revision + 1,
  });
}
if (typeof window !== "undefined")
  window.addEventListener("storage", (e) => {
    if (e.key === key || e.key === null) setMode(preference(), false);
  });

export function reportActions(socket: Pick<WebSocket, "send" | "readyState">) {
  let previous = "";
  function report() {
    const { ready, available } = display();
    const key = ready ? "3d:" + available.join(",") : "";
    if (key === previous || socket.readyState !== 1) return;
    previous = key;
    socket.send(
      JSON.stringify({
        type: "avatar_actions",
        version: 1,
        revision: display().revision,
        renderer: ready ? "3d" : "2d",
        actions: ready ? available : [],
      }),
    );
  }
  report();
  return observe(report);
}

export async function readRig() {
  const file = await bundle();
  if (!file) throw Error("Choose the local motion study preview.json first.");
  return JSON.parse(await file.text());
}
export async function installRig(file: File) {
  if (!file.size || file.size > 128 * 1024 * 1024)
    throw Error("Choose a rig JSON file up to 128 MB.");
  const { validate } = await import("./renderer");
  validate(JSON.parse(await file.text()));
  await bundle(file);
  setMode("file", true);
}
