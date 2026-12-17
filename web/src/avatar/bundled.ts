import { pairedFetch } from "@/desktop/pairing";
import { backendBase } from "@/desktop/runtime";

async function fetchModel(path: string, signal?: AbortSignal) {
  const res = await pairedFetch(backendBase().http + "/api/avatar/rig" + path, { signal });
  if (!res.ok) throw Error("Aiko model request failed (" + res.status + ")");
  return res;
}

export async function readBundledRig(revision: string, signal: AbortSignal) {
  const res = await fetchModel("?v=" + encodeURIComponent(revision), signal);
  return res.json();
}

export async function readModelLicense() {
  const res = await fetchModel("/license");
  return res.text();
}
