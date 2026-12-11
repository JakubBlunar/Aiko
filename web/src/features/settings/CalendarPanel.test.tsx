import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { localMinuteDate } from "@/lib/time";
import { CalendarPanel, calendarMonthBounds } from "./CalendarPanel";

describe("local appointment dates", () => {
  it("requests a half-open local calendar month across a year boundary", () => {
    expect(calendarMonthBounds("2026-12")).toEqual([
      new Date(2026, 11, 1).toISOString(), new Date(2027, 0, 1).toISOString(),
    ]);
    expect(calendarMonthBounds("")).toBeNull();
  });

  it("preserves local wall time and rejects normalized or missing dates", () => {
    expect(localMinuteDate("2028-02-29T18:15")).toEqual(new Date(2028, 1, 29, 18, 15));
    expect(localMinuteDate("2026-02-29T18:15")).toBeNull();
    expect(localMinuteDate("")).toBeNull();
  });

  it("offers both appointment times and a month picker in the manual panel", () => {
    const html = renderToStaticMarkup(<CalendarPanel />);
    expect(html.match(/type="datetime-local"/g)).toHaveLength(2);
    expect(html).toContain('type="month"');
    expect(html).toContain("Add appointment");
  });
});
