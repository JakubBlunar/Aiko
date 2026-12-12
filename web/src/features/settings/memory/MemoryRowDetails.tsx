import { useState } from "react";
import type { Memory } from "@/types";
import { formatDateTime } from "@/lib/time";
import { SourceReader } from "../archive/ArchiveContent";

const labels: Record<string, string> = {
  preference: "About you · preferences", self: "About Aiko", self_tagged: "A note Aiko saved",
  promise: "A promise", pursuit_note: "A pursuit note", fact: "A fact",
  diary: "Diary entry", knowledge: "Learned information", topic_digest: "Topic summary",
  pre_thought: "An earlier thought",
};
export const memoryKindLabel = (kind: string) => labels[kind] ?? kind.replaceAll("_", " ");

export function MemoryRowDetails({ memory }: { memory: Memory }) {
  const [reading, setReading] = useState(false);
  return <div className="mt-1 text-[11px] text-ink-100/65">
    <details>
      <summary className="cursor-pointer">Memory details</summary>
      <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3">
        <dt>Stored kind</dt><dd>{memory.kind}</dd>
        <dt>Written</dt><dd>{formatDateTime(memory.created_at, "Unknown")}</dd>
        <dt>Last used</dt><dd>{formatDateTime(memory.last_used_at, "No use recorded")}</dd>
      </dl>
      {memory.tier !== "archive" && <p>Archive keeps this memory for strong matches and lowers its priority in ordinary recall.</p>}
    </details>
    {memory.source_message_id != null && <button type="button" className="mt-1 underline"
      onClick={() => setReading(true)}>Open source message</button>}
    {reading && memory.source_message_id != null && <SourceReader id={memory.source_message_id}
      onClose={() => setReading(false)} />}
    {memory.tier === "archive" && <p>Archived. A strong match can still bring this back.</p>}
  </div>;
}
