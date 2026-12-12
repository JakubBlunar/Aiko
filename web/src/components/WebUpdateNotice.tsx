import { useEffect, useState } from "react";

export function WebUpdateNotice() {
  const [available, setAvailable] = useState(false);
  useEffect(() => {
    const workers = navigator.serviceWorker;
    if (!workers) return;
    let previous = workers.controller;
    const changed = () => {
      const current = workers.controller;
      if (previous && current && current !== previous) setAvailable(true);
      previous = current ?? previous;
    };
    workers.addEventListener("controllerchange", changed);
    return () => workers.removeEventListener("controllerchange", changed);
  }, []);
  return available ? <aside role="status"
    className="fixed bottom-4 right-4 z-[100] rounded border border-white/20 bg-slate-900 px-4 py-2 text-sm text-white">
    An updated version of Aiko is ready. <button className="underline" onClick={() => location.reload()}>
      Reload to update
    </button>
  </aside> : null;
}
