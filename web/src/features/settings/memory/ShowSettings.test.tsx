import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ShowSettings } from "./ShowSettings";
import { api } from "../../../api";

vi.mock("../../../api", () => ({ api: { showSources: vi.fn() } }));

describe("show sources", () => {
  it("explains TVmaze disclosure without contacting a provider or loading history on mount", () => {
    const html = renderToStaticMarkup(<ShowSettings />);
    expect(html).toContain("TVmaze");
    expect(html).toContain("series ID, season and episode number");
    expect(html).toContain("CC BY-SA");
    expect(html).toContain("finished episode");
    expect(html).toContain("send the anime title to TVmaze");
    expect(html).toContain("version or season");
    expect(api.showSources).not.toHaveBeenCalled();
    expect(html).not.toContain("type=\"file\"");
  });
});
