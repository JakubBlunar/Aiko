import { afterEach, expect, it, vi } from "vitest";
import { confirmDraft, draftSent, sessionDraft, updateDraft } from "./sessionDraft";

afterEach(() => vi.unstubAllGlobals());

it("restores drafts per session and clears only the matching submitted version", async () => {
  const values = new Map<string, string>();
  vi.stubGlobal("sessionStorage", {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, value),
    removeItem: (key: string) => values.delete(key),
  });
  updateDraft("first", { text: "A private draft" });
  updateDraft("other", { text: "Keep this" });
  draftSent("first", "id-one");
  confirmDraft("first", "different");
  expect(sessionDraft("first").text).toBe("A private draft");
  vi.resetModules();
  const restored = await import("./sessionDraft");
  expect(restored.sessionDraft("first").waitingFor).toBe("id-one");
  restored.updateDraft("first", { text: "A later edit" });
  restored.confirmDraft("first", "id-one");
  expect(restored.sessionDraft("first").text).toBe("A later edit");
  restored.draftSent("first", "id-two");
  restored.confirmDraft("first", "id-two");
  expect(restored.sessionDraft("first").text).toBe("");
  expect(restored.sessionDraft("other").text).toBe("Keep this");
});
