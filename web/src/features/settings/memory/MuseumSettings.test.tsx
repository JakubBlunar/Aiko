import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { MuseumSettings } from "./MuseumSettings";

describe("museum consent", () => {
  it("explains the external recipient and reflects the stored opt-in", () => {
    const render = (enabled: boolean) => renderToStaticMarkup(
      <MuseumSettings enabled={enabled} saving={enabled} images={enabled}
        onChange={vi.fn()} onImages={vi.fn()} />,
    );
    expect(render(false)).toContain("Art Institute of Chicago");
    expect(render(false)).toContain("topic");
    expect(render(false)).not.toContain("checked=");
    expect(render(false)).toContain("local Ollama");
    expect(render(false).match(/disabled=/g)).toHaveLength(1);
    expect(render(true).match(/checked=/g)).toHaveLength(2);
    expect(render(true)).toContain("checked=");
    expect(render(true)).toContain("disabled=");
  });
});
