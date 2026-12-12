import { useLayoutEffect } from "react";

// The visual viewport contracts above a docked phone keyboard. A focused
// textarea alone isn't enough (hardware keyboard, or dismissed keyboard).
export function trackMobileViewport(viewport: VisualViewport, root: HTMLElement) {
  const update = () => {
    if (viewport.scale !== 1) return;
    root.style.setProperty("--visible-height", `${viewport.height}px`);
    root.style.setProperty("--visible-top", `${viewport.offsetTop}px`);
    // Ignore small differences from collapsing browser chrome. Panning
    // moves offsetTop but does not change the keyboard's height.
    root.toggleAttribute("data-mobile-keyboard", root.clientHeight - viewport.height >= 100);
  };
  update();
  viewport.addEventListener("resize", update);
  viewport.addEventListener("scroll", update);
  return () => {
    viewport.removeEventListener("resize", update);
    viewport.removeEventListener("scroll", update);
    root.style.removeProperty("--visible-height");
    root.style.removeProperty("--visible-top");
    root.removeAttribute("data-mobile-keyboard");
  };
}

export function useMobileViewport(mobile: boolean) {
  useLayoutEffect(() => {
    if (mobile && window.visualViewport) {
      return trackMobileViewport(window.visualViewport, document.documentElement);
    }
  }, [mobile]);
}
