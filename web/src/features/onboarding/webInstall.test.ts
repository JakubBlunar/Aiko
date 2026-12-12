import { afterEach, expect, it, vi } from "vitest";

afterEach(() => vi.unstubAllGlobals());

async function boot(secure: boolean, standalone = false) {
  vi.resetModules();
  const host = Object.assign(new EventTarget(), {
    isSecureContext: secure,
    matchMedia: () => ({ matches: standalone }),
  });
  vi.stubGlobal("window", host);
  vi.stubGlobal("navigator", {});
  const install = await import("./webInstall");
  install.listenForWebInstall();
  return { host, install };
}

it("only captures native offers for eligible browsing contexts", async () => {
  for (const [secure, standalone, expected] of [
    [false, false, "insecure"], [true, true, "hidden"], [true, false, "manual"],
  ] as const) {
    const { host, install } = await boot(secure, standalone);
    expect(install.installState()).toBe(expected);
    const offer = new Event("beforeinstallprompt", { cancelable: true });
    host.dispatchEvent(offer);
    expect(offer.defaultPrevented).toBe(expected === "manual");
  }
});

it("consumes each offer once and preserves a later install notification", async () => {
  const { host, install } = await boot(true);
  for (const installed of [false, true]) {
    const prompt = vi.fn();
    const offer = Object.assign(new Event("beforeinstallprompt", { cancelable: true }), {
      prompt, userChoice: Promise.resolve({ outcome: "dismissed" }),
    });
    host.dispatchEvent(offer);
    const pending = install.requestWebInstall();
    void install.requestWebInstall();
    if (installed) host.dispatchEvent(new Event("appinstalled"));
    await pending;
    expect(prompt).toHaveBeenCalledOnce();
    expect(install.installState()).toBe(installed ? "hidden" : "manual");
  }
});
