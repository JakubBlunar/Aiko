import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { IdleLifeTimeline, WorldIdleLife } from "./WorldIdleLife";
import type { IdleLifeEvent } from "./world/idleLifeTypes";

describe("idle-life timeline", () => {
  it("offers decision filters and explains a rejection before opening its evidence", () => {
    const panel = renderToStaticMarkup(<WorldIdleLife items={[]} />);
    for (const kind of ["plan_rejected", "model_options", "candidates", "planning_fallback", "context_attribution"])
      expect(panel).toContain(`value="${kind}"`);
    const base = { id: 8, event_key: null, run_id: "r", worker: "away_activity", actor: "autonomous",
      occurred_at: "", recorded_at: "", last_seen_at: "", observations: 1 };
    const html = renderToStaticMarkup(<IdleLifeTimeline events={[
      { ...base, kind: "plan_rejected", payload: { reason: "household_choice_not_offered" } },
      { ...base, id: 9, kind: "model_options", payload: { offered: [{}, {}] } },
    ]} />);
    const summaries = [...html.matchAll(/<summary[^>]*>(.*?)<\/summary>/gs)].map(match => match[1]);
    expect(summaries[0]).toContain("The plan chose a household action that was not offered.");
    expect(summaries[1]).toContain("2 options offered to Aiko");
  });

  it("distinguishes a held interval from actual steps and escapes data", () => {
    const event: IdleLifeEvent = { id: 7, event_key: null, run_id: "run-7", worker: "away_activity",
      actor: "autonomous", kind: "admission", occurred_at: "2026-11-15T12:00:00Z",
      recorded_at: "2026-11-14T12:00:00Z", last_seen_at: "2026-11-14T12:01:00Z",
      observations: 4, payload: { reason: "shared_hold", source_id: 3, text: "<script>" } };
    const html = renderToStaticMarkup(<IdleLifeTimeline events={[event]} />);
    expect(html).toContain("shared_hold");
    expect(html).toContain("4 observations");
    expect(html).toContain("Narrative time");
    expect(html).toContain("Event #7");
    expect(html).not.toContain("<script>");
    expect(html).toContain("source_id");
  });
});
