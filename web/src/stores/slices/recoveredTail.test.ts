import { describe, expect, it } from "vitest";
import type { ChatMessage } from "../../types";
import { mergeRecoveredTail, type InterruptedChat } from "./recoveredTail";

function row(id: string, role: ChatMessage["role"], content: string, backendId?: number): ChatMessage {
  return { id, role, content, createdAt: "2026-10-01", backendId };
}
const gap: InterruptedChat = { session: "s", generation: 1, lastSaved: 7, user: "u", partial: "p", open: true };
const user = row("u", "user", "Tell me about it", 7);
const partial = { ...row("p", "assistant", "There was"), failure: "Connection lost" };

describe("reconnect transcript reconciliation", () => {
  it("replaces a matching partial and preserves newer live rows and their stable keys", () => {
    const complete = row("hist_8", "assistant", "There was a bell.", 8);
    const live = row("late", "system", "Just arrived", 9);
    const rows = mergeRecoveredTail([user, partial, live], [user, complete], gap);
    expect(rows.map(m => m.id)).toEqual(["u", "hist_8", "late"]);
  });

  it("keeps the marked partial when a different turn or nudge is the only saved answer", () => {
    const other = row("other", "user", "What time is it?", 8);
    const answer = row("answer", "assistant", "There was a delay.", 9);
    expect(mergeRecoveredTail([user, partial], [user, other, answer], gap)).toContain(partial);
    expect(mergeRecoveredTail([user, partial], [user, { ...answer, kind: "proactive" }], gap))
      .toContain(partial);
  });

  it("uses the terminal message ID even when final cleanup changed the displayed prefix", () => {
    const complete = row("hist_8", "assistant", "A bell rang.", 8);
    expect(mergeRecoveredTail([user, partial], [user, complete], gap, 8)).toHaveLength(2);
  });

  it("preserves previously paged rows only outside a full page and consumes each user echo once", () => {
    const older = row("old", "user", "Earlier page", 1);
    const once = row("one", "user", "Repeat");
    const twice = row("two", "user", "Repeat");
    const rows = mergeRecoveredTail([older, user, once, twice],
      [user, row("hist_8", "user", "Repeat", 8)], gap, undefined, true);
    expect(rows.map(m => [m.id, m.backendId])).toEqual([["old", 1], ["u", 7], ["one", 8], ["two", undefined]]);
    expect(mergeRecoveredTail([older, user], [], gap)).toEqual([]);
  });
});
