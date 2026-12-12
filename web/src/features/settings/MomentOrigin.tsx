import { useEffect, useState } from "react";
import { api } from "@/api";
import { formatDateTime } from "@/lib/time";

type Origin = Awaited<ReturnType<typeof api.sharedMomentOrigin>>;

export function MomentOrigin({ momentId, messageIds }: { momentId: number; messageIds: number[] }) {
  const [open, setOpen] = useState(false);
  const [origin, setOrigin] = useState<Origin | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    const request = new AbortController();
    const deleted = (event: Event) => {
      if ((event as CustomEvent<number[]>).detail.some((id) => messageIds.includes(id))) {
        request.abort();
        setOrigin(null);
        setError("Original message unavailable.");
      }
    };
    window.addEventListener("aiko-messages-deleted", deleted);
    api.sharedMomentOrigin(momentId, request.signal).then(result => {
      if (!request.signal.aborted) setOrigin(result);
    }).catch(error => {
      if (!request.signal.aborted) setError(String(error).includes("404")
        ? "Original message unavailable." : "Couldn't load the original message.");
    });
    return () => {
      request.abort();
      window.removeEventListener("aiko-messages-deleted", deleted);
    };
  }, [open, momentId, messageIds]);

  return <div className="mt-2">
    <button type="button" className="text-xs underline" aria-expanded={open} onClick={() => {
      setOrigin(null);
      setError("");
      setOpen(!open);
    }}>{open ? "Hide original message" : "Open original message"}</button>
    {open && (origin ? <blockquote className="mt-2 border-l border-white/20 pl-3">
      <div className="text-[11px] text-ink-100/55">
        {origin.role === "user" ? "You" : "Aiko"} · {formatDateTime(origin.created_at, origin.created_at)}
      </div>
      <p className="whitespace-pre-wrap break-words">{origin.excerpt}{origin.truncated && "…"}</p>
    </blockquote> : <p role="status">{error || "Loading original message…"}</p>)}
  </div>;
}
