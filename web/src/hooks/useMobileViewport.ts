import { useLayoutEffect } from "react";

export function useMobileViewport(mobile: boolean) {
  useLayoutEffect(() => {
    const viewport = window.visualViewport;
    if (!mobile || !viewport) return;
    const style = document.documentElement.style;
    const update = () => {
      if (viewport.scale !== 1) return;
      style.setProperty("--visible-height", `${viewport.height}px`);
      style.setProperty("--visible-top", `${viewport.offsetTop}px`);
    };
    update();
    viewport.addEventListener("resize", update);
    viewport.addEventListener("scroll", update);
    return () => {
      viewport.removeEventListener("resize", update);
      viewport.removeEventListener("scroll", update);
      style.removeProperty("--visible-height");
      style.removeProperty("--visible-top");
    };
  }, [mobile]);
}
