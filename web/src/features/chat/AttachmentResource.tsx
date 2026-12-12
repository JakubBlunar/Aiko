import { useEffect, useState, type ReactNode } from "react";
import { pairedFetch, webGrant } from "@/desktop/pairing";
import { attachmentUrl } from "./chatFormat";

export function AttachmentResource({ path, children }: {
  path: string; children: (url: string | undefined) => ReactNode;
}) {
  const url = attachmentUrl(path);
  const grant = webGrant();
  const [blob, setBlob] = useState<{ source: string; url: string } | null>(null);
  useEffect(() => {
    if (!grant) return;
    const controller = new AbortController();
    let local: string | undefined;
    void pairedFetch(url, { signal: controller.signal }).then(async response => {
      if (!response.ok) return;
      const data = await response.blob();
      if (controller.signal.aborted) return;
      const type = /^(image\/(png|jpeg|gif|webp)|text\/plain)\b/i.test(data.type)
        ? data.type : "application/octet-stream";
      local = URL.createObjectURL(data.slice(0, data.size, type));
      setBlob({ source: url, url: local });
    }).catch(() => {});
    return () => { controller.abort(); if (local) URL.revokeObjectURL(local); };
  }, [url, grant]);
  return <>{children(grant ? (blob?.source === url ? blob.url : undefined) : url)}</>;
}
