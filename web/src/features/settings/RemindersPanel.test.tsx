import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ReminderHistory } from "./RemindersPanel";

describe("reminder history", () => {
  it("shows outcomes and offers a source only for a retained delivery", () => {
    const time = "2026-10-02T08:00:00Z";
    const delivered = { id: 1, text: "Bring tuner", due_at: time, fired_at: time, cancelled_at: null };
    const html = renderToStaticMarkup(<ReminderHistory history={[
      { ...delivered, message_id: 7 },
      { ...delivered, id: 2, text: "Return book", message_id: null },
      { ...delivered, id: 3, text: "Collect parcel", fired_at: null, cancelled_at: time, message_id: null },
    ]} />);
    expect(html.match(/Open message/g)).toHaveLength(1);
    expect(html.match(/Delivered/g)).toHaveLength(2);
    expect(html).toContain("Cancelled");
    expect(html).toContain("Return book");
    expect(html).toContain("Collect parcel");
    expect(renderToStaticMarkup(<ReminderHistory history={[]} />)).toBe("");
  });
});
