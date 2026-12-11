import { describe, expect, it, vi } from "vitest";
import { applyHistoryCleared } from "./historyCleared";

const { state } = vi.hoisted(() => ({ state: {
  sessionKey: "fiction:first", clearMessages: vi.fn(),
  setHistoryHasMore: vi.fn(), pushSystemMessage: vi.fn(),
} }));
vi.mock("@/store", () => ({ useAssistantStore: { getState: () => state } }));

describe("clear confirmations", () => {
  it("applies the HTTP result and matching socket broadcast once", () => {
    applyHistoryCleared(state.sessionKey, "same-operation");
    applyHistoryCleared(state.sessionKey, "same-operation");
    expect(state.clearMessages).toHaveBeenCalledTimes(1);
    expect(state.setHistoryHasMore).toHaveBeenCalledWith(false);
    expect(state.pushSystemMessage).toHaveBeenCalledTimes(1);
  });

  it("ignores a clear delivered after switching away", () => {
    vi.clearAllMocks();
    applyHistoryCleared("fiction:other", "other-operation");
    expect(state.clearMessages).not.toHaveBeenCalled();
  });
});
