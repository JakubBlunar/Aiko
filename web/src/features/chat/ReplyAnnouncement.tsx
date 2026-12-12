import { useEffect, useState } from "react";

const eventName = "aiko-reply-announcement";

export function announceReply(text: string, failed = false) {
  if (text) window.dispatchEvent(new CustomEvent(eventName, { detail: { text, failed } }));
}

export function ReplyAnnouncement() {
  const [notice, setNotice] = useState({ sequence: 0, text: "", failed: false });
  useEffect(() => {
    const receive = (event: Event) => setNotice((previous) => ({
      sequence: previous.sequence + 1, ...(event as CustomEvent<{ text: string; failed: boolean }>).detail,
    }));
    window.addEventListener(eventName, receive);
    return () => window.removeEventListener(eventName, receive);
  }, []);
  return <div className="sr-only" role={notice.failed ? "alert" : "status"} aria-live="polite" aria-atomic="true">
    <span key={notice.sequence}>{notice.text}</span>
  </div>;
}
