import { useState } from "react";
import type { AvatarProfile } from "@/types";
import { readModelLicense } from "./bundled";
import {
  installRig,
  rigSource,
  selectRenderer,
  selectMotion,
  type MotionPreference,
  update,
  useDisplay,
} from "./display";
import { seats, type Seat } from "./catalogue";

export function RendererSettings({ manifest }: { manifest: AvatarProfile }) {
  const s = useDisplay();
  const [license, setLicense] = useState<string | null>("");
  const source = rigSource(manifest, s.mode);
  const bundled = !!manifest.rig_revision;

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  if (manifest.entry_filename && manifest.entry_filename !== "Alexia.model3.json") return null;
  return (
    <fieldset className="space-y-2 rounded-xl border border-white/10 p-3 text-xs">
      <legend>Model on this device</legend>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-pressed={source === "live" || (!!s.error && !!manifest.entry_filename)}
          disabled={loading || !manifest.entry_filename}
          className="rounded-lg border border-white/20 px-3 py-2 aria-pressed:bg-white/15"
          onClick={() => {
            setError("");
            selectRenderer(false);
          }}
        >
          Live2D
        </button>
        <button
          type="button"
          aria-pressed={!s.error && source !== "live" && !(bundled && source === "file")}
          disabled={loading}
          className="rounded-lg border border-white/20 px-3 py-2 aria-pressed:bg-white/15"
          onClick={() => {
            setError("");
            selectRenderer(true);
          }}
        >
          {bundled && source === "file" ? "Use bundled 3D" : s.error ? "Retry 3D" : "3D"}
        </button>
        <label className="cursor-pointer rounded-lg border border-white/20 px-3 py-2">
          {loading ? "Checking…" : "Choose 3D file"}
          <input
            className="sr-only"
            type="file"
            accept=".json"
            disabled={loading}
            onChange={async (e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              setLoading(true);
              setError("");
              try {
                await installRig(file);
              } catch {
                setError("Could not save this rig. Check the file and device storage.");
              } finally {
                setLoading(false);
              }
            }}
          />
        </label>
      </div>
      <p role="status">
        {error ||
          s.error ||
          (source !== "live"
            ? s.ready
              ? s.wardrobeNotice || (source === "file" ? "3D active (local file)" : "3D active")
              : "Preparing 3D…"
            : "Live2D active.")}
      </p>
      {!manifest.entry_filename && <p>Install Alexia separately to enable Live2D.</p>}
      {bundled && (
        <details
          onToggle={async (e) => {
            if (!e.currentTarget.open || license) return;
            setLicense("");
            try {
              setLicense(await readModelLicense());
            } catch {
              setLicense(null);
            }
          }}
        >
          <summary className="cursor-pointer">
            Aiko 3D · Based on Alexia · Noncommercial license
          </summary>
          <div className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap break-words">
            {license === null
              ? "Could not load the license. Reopen to retry."
              : license || "Loading…"}
          </div>
        </details>
      )}
      {s.ready && (
        <>
          <label className="flex items-center gap-2">
            Pose
            <select
              className="rounded bg-black/50 p-1"
              value={s.pinned ?? ""}
              onChange={(e) =>
                update({ pinned: (e.target.value || undefined) as Seat | undefined })
              }
            >
              <option value="">Automatic</option>
              {seats.map((id, i) => (
                <option key={id} value={id}>
                  {["Standing", "Seated", "Cross-legged"][i]}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-wrap items-center gap-2">
            3D motion
            <select
              className="rounded bg-black/50 p-1"
              value={s.motion}
              onChange={(e) => selectMotion(e.target.value as MotionPreference)}
            >
              <option value="system">System ({s.systemReduced ? "reduced" : "full"})</option>
              <option value="full">Full motion</option>
              <option value="reduced">Reduced motion</option>
            </select>
          </label>
        </>
      )}
    </fieldset>
  );
}
