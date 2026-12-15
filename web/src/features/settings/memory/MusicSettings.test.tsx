import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { MusicSettings } from "./MusicSettings";

describe("music discovery consent", () => {
  it("explains the outgoing tag and contact before enabling", () => {
    const html = renderToStaticMarkup(
      <MusicSettings enabled={false} saving={false} onChange={vi.fn()} />,
    );
    expect(html).toContain("MusicBrainz");
    expect(html).toContain("broad music tag");
    expect(html).toContain("public contact");
    expect(html).toContain("no audio");
    expect(html).toContain("disabled=");
    expect(html).not.toContain("remove contact");
  });

  it("shows a single removal control without echoing the configured contact", () => {
    const html = renderToStaticMarkup(
      <MusicSettings enabled saving onChange={vi.fn()} />,
    );
    expect(html).toContain("Disable discovery and remove contact");
    expect(html).toContain("disabled=");
    expect(html).not.toContain("<input");
  });
});
