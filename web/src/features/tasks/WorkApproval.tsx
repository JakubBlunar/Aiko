import type { TaskInputRequest } from "@/types";

export function WorkApproval({ approval, disabled, decide }: {
  approval: NonNullable<TaskInputRequest["approval"]>;
  disabled?: boolean;
  decide: (choice: string) => void;
}) {
  const title = approval.tool.replace(/[_-]+/g, " ");
  return <section aria-label="Operation approval" className="space-y-2 text-sm">
    <strong className="break-words">{title}</strong>
    <p>{approval.server} · {approval.effect === "write" ? "Can change external data" : "Effect unknown"}</p>
    <dl>{Object.entries(approval.arguments).map(([name, value]) => <div key={name}>
      <dt className="font-medium">{name}</dt>
      <dd className="whitespace-pre-wrap break-all">{typeof value === "string" ? value : JSON.stringify(value, null, 2)}</dd>
    </div>)}</dl>
    <div className="flex flex-wrap gap-2">{[
      ["approve", "Allow once"], ["approve all", "Allow this action until restart"], ["deny", "Don't allow"],
    ].map(([choice, label]) => <button key={choice} type="button" disabled={disabled}
      onClick={() => decide(choice)} className="rounded border border-white/20 px-3 py-2 text-xs">{label}</button>)}</div>
  </section>;
}
