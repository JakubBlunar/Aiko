import { useEffect, useState } from "react";
import { api } from "../../api";
import { buildId } from "../../crashContext";
import { isTauri } from "../../desktop/runtime";

export function BuildVersions() {
  const [backend, setBackend] = useState("Checking…");
  const [shell, setShell] = useState(isTauri() ? "Checking…" : "Browser");
  useEffect(() => {
    let current = true;
    api.readiness().then((result) => { if (current) setBackend(result.build_id || "Unavailable"); })
      .catch(() => { if (current) setBackend("Unavailable"); });
    if (isTauri()) import("@tauri-apps/api/app").then((app) => app.getVersion())
      .then((version) => { if (current) setShell(`Desktop ${version}`); })
      .catch(() => { if (current) setShell("Desktop (version unavailable)"); });
    return () => { current = false; };
  }, []);
  return <dl className="grid grid-cols-[auto_1fr] gap-x-3 break-all text-xs">
    <dt>Shell</dt><dd>{shell}</dd><dt>Web build</dt><dd>{buildId()}</dd>
    <dt>Backend build</dt><dd>{backend}</dd>
  </dl>;
}
