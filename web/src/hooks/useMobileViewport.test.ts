import { expect, it, vi } from "vitest";
import { trackMobileViewport } from "./useMobileViewport";

it("reclaims mobile chat space only while the keyboard shrinks the viewport", () => {
  const viewport = Object.assign(new EventTarget(), { height: 640, offsetTop: 0, scale: 1 });
  const root = {
    clientHeight: 667,
    style: { setProperty: vi.fn(), removeProperty: vi.fn() },
    toggleAttribute: vi.fn(),
    removeAttribute: vi.fn(),
  };
  const dispose = trackMobileViewport(viewport as VisualViewport, root as unknown as HTMLElement);
  expect(root.toggleAttribute).toHaveBeenLastCalledWith("data-mobile-keyboard", false);
  viewport.height = 366;
  viewport.dispatchEvent(new Event("resize"));
  expect(root.style.setProperty).toHaveBeenCalledWith("--visible-height", "366px");
  expect(root.toggleAttribute).toHaveBeenLastCalledWith("data-mobile-keyboard", true);
  viewport.offsetTop = 265;
  viewport.dispatchEvent(new Event("scroll"));
  expect(root.style.setProperty).toHaveBeenCalledWith("--visible-top", "265px");
  expect(root.toggleAttribute).toHaveBeenLastCalledWith("data-mobile-keyboard", true);
  viewport.height = 667;
  viewport.offsetTop = 0;
  viewport.dispatchEvent(new Event("resize"));
  expect(root.toggleAttribute).toHaveBeenLastCalledWith("data-mobile-keyboard", false);
  viewport.scale = 2;
  viewport.height = 333;
  viewport.dispatchEvent(new Event("resize"));
  expect(root.toggleAttribute).toHaveBeenCalledTimes(4);
  dispose();
  expect(root.removeAttribute).toHaveBeenCalledWith("data-mobile-keyboard");
  expect(root.style.removeProperty).toHaveBeenCalledWith("--visible-height");
  expect(root.style.removeProperty).toHaveBeenCalledWith("--visible-top");
  viewport.scale = 1;
  viewport.dispatchEvent(new Event("resize"));
  viewport.dispatchEvent(new Event("scroll"));
  expect(root.toggleAttribute).toHaveBeenCalledTimes(4);
});
