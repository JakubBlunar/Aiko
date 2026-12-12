import { Live2DFactory } from "pixi-live2d-display";
import { pairedFetch, webGrant } from "@/desktop/pairing";

/** Resolve authenticated desktop assets through local blobs for Pixi's image and XHR loaders. */
export async function modelSource(url: string, signal: AbortSignal, blobs: Set<string>) {
  if (!webGrant()) return url;
  const response = await pairedFetch(url, { signal });
  if (!response.ok) throw new Error("Could not read the paired avatar manifest.");
  const json = { ...await response.json(), url };
  const runtime = Live2DFactory.findRuntime(json);
  if (!runtime) throw new Error("Unsupported avatar manifest.");
  const settings = runtime.createModelSettings(json);
  const resources = new Map<string, string>();
  await Promise.all([...new Set(settings.getDefinedFiles())].map(async file => {
    const source = new URL(file, url);
    if (source.origin !== new URL(url).origin || !source.pathname.startsWith("/avatar/")) return;
    const asset = await pairedFetch(source, { signal });
    if (!asset.ok) return;
    const blob = await asset.blob();
    signal.throwIfAborted();
    const local = URL.createObjectURL(blob);
    blobs.add(local);
    resources.set(file, local);
  }));
  const resolve = settings.resolveURL.bind(settings);
  settings.resolveURL = path => resources.get(path) ?? resolve(path);
  return settings;
}
