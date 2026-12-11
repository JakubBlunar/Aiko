import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { GoalCard } from "./GoalsPanel";
import type { JournalGoal } from "@/types";

const goal: JournalGoal = {
  id: 2, summary: "Try a short duet", archived: false, revision: "r1",
  created_at: "2026-12-10T18:00:00Z", source: "self_tag", reflection_count: 2,
  progress: [
    { label: "Reported step", text: "Played the opening bars.", at: "2026-12-10T18:00:00Z" },
    { label: "Intention", text: "Try a slower tempo.", at: "2026-12-11T09:00:00Z" },
  ],
};

describe("goal journal", () => {
  it("keeps reported progress and a newer personal note separately labelled", () => {
    const html = renderToStaticMarkup(<GoalCard goal={goal} busy={false} onChange={async () => true} />);
    expect(html).toContain("Try a short duet");
    expect(html).toContain("Reported step");
    expect(html).toContain("Played the opening bars.");
    expect(html).toContain("Intention");
    expect(html).toContain("Try a slower tempo.");
    expect(html).toContain(">Archive</button>");
  });
  it("offers restore for an archived goal and omits missing progress", () => {
    const html = renderToStaticMarkup(<GoalCard goal={{ ...goal, archived: true, progress: [] }}
      busy={false} onChange={async () => true} />);
    expect(html).toContain(">Restore</button>");
    expect(html).not.toContain("Reported step");
  });
});
