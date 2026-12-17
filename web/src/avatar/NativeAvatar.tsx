import { useEffect, useRef } from "react";
import { useAssistantStore } from "@/store";
import { useWorldStore } from "@/stores/useWorldStore";
import { useWindowVisible } from "@/hooks/useWindowVisible";
import { isTauri } from "@/desktop/runtime";
import { GlobalMouseSource } from "@/live2d/GlobalMouseSource";
import { WindowMouseSource } from "@/live2d/WindowMouseSource";
import { readRenderEnvironment, resolveRenderBudget } from "@/live2d/renderBudget";
import { isMobileViewport } from "@/hooks/useIsMobile";
import { type Context, clamp } from "./catalogue";
import type { IdlePreview } from "./quietMoments";
import { Director, type Frame } from "./director";
import { readBundledRig } from "./bundled";
import { display, readRig, reducedMotion, update } from "./display";
import { build } from "./renderer";
import { wardrobeNotice } from "./wardrobe";

export interface Inspection {
  time?: number;
  offset?: number;
  angle: number;
  portrait?: boolean;
  expression?: string;
  frame?: Frame;
  idle?: IdlePreview;
  asset?: () => Promise<unknown>;
  reset?: () => void;
}

function snapshot(gaze?: [number, number]): Context {
  const s = useAssistantStore.getState(),
    live = s.liveEmbodiment,
    plan = live?.plan;
  const world = useWorldStore.getState().world?.state,
    settings = s.avatar?.settings;
  const outfit = s.avatar?.resolved_outfit;
  const prefs = display();
  return {
    reaction: s.reaction,
    voice: s.voiceMode,
    speaking: s.ttsState === "speaking" || s.voiceMode === "speaking",
    speechText: s.ttsState === "speaking" ? s.ttsText : undefined,
    amplitude: s.audioAmplitude,
    composing: s.composing,
    hearing: !!s.currentPartial,
    inputLevel: s.audioLevel,
    thinking: s.turnInProgress,
    sleep: plan?.degrade_to_sleep ? "asleep" : (s.sleep?.status ?? "awake"),
    energy: (settings?.expressiveness ?? 1) * (s.vitality?.expressivenessMult ?? 1),
    lowEnergy: s.vitality?.energy != null && s.vitality.band === "low",
    mood: s.mood.label,
    valence: s.mood.valence,
    arousal: s.mood.arousal,
    inertia: settings?.mood_inertia_damping ?? true,
    activity:
      live?.world_activity && live.world_activity !== world?.activity
        ? live.world_activity
        : world?.canonical_activity === "reading" || world?.canonical_activity === "stretching"
          ? world.canonical_activity
          : world?.activity || "",
    posture: live?.world_posture || world?.posture || "",
    attention: live?.attention_target || plan?.attention_target || "",
    previewExpression: s.reaction.startsWith("preview_expression_")
      ? s.avatar?.reaction_mapping[s.reaction]
      : undefined,
    affectTarget: s.avatar?.reaction_affect_targets?.[s.reaction],
    gazeClass: plan?.gaze_class,
    listenPosture: plan?.listen_posture,
    glance: plan?.return_glance,
    bodyClass: plan?.body_class,
    breathClass: plan?.breath_class,
    expressionClass: plan?.expression_class,
    tone: plan?.reaction_tone,
    intensity: plan?.reaction_intensity,
    gaze,
    pinned: prefs.pinned,
    reduced: reducedMotion(prefs),
    outfit: outfit === "pajamas" || outfit === "pajamas_hooded" ? outfit : "day",
    accessories: settings?.accessory_state ?? {},
    seatAvailable: true,
  };
}

export function NativeAvatar({
  scale,
  entry,
  rigRevision,
  revision,
  inspect,
}: {
  scale: number;
  entry: string;
  rigRevision?: string;
  revision: number;
  inspect?: Inspection;
}) {
  const host = useRef<HTMLDivElement>(null);
  const visible = useWindowVisible();
  const covered = useAssistantStore((s) => s.avatarCovered);
  const active = visible && !covered;
  const enabled = useRef(active);
  const onVisibility = useRef(() => {});
  const size = useRef(scale);
  size.current = scale;
  useEffect(() => {
    enabled.current = active;
    onVisibility.current();
  }, [active]);
  useEffect(() => {
    const container = host.current!;
    // Allocate a fresh context even during StrictMode's setup/cleanup probe.
    const canvas = document.createElement("canvas");
    Object.assign(canvas.style, { width: "100%", height: "100%", display: "block" });
    container.appendChild(canvas);
    const abort = new AbortController(),
      signal = abort.signal;
    let raf = 0;
    let offMouse = () => {},
      offStore = () => {};
    function release() {
      abort.abort();
      cancelAnimationFrame(raf);
      offMouse();
      offStore();
      canvas.remove();
      onVisibility.current = () => {};
      if (inspect) inspect.reset = undefined;
    }
    function fail(error: unknown) {
      if (signal.aborted) return;
      console.warn(entry ? "Falling back to Live2D" : "3D renderer unavailable", error);
      release();
      if (display().revision === revision)
        update({
          ready: false,
          available: [],
          error:
            (entry ? "Using Live2D. " : "") +
            "Could not load 3D. Check WebGL2 and retry in Avatar settings.",
        });
    }
    canvas.addEventListener("webglcontextlost", fail, { signal });
    async function load() {
      const raw = await (inspect?.asset
        ? inspect.asset()
        : rigRevision
          ? readBundledRig(rigRevision, signal)
          : readRig());
      signal.throwIfAborted();
      const draw = await build(canvas, raw, signal);
      const notice = wardrobeNotice(raw.meshes);
      signal.throwIfAborted();
      const mouse = isTauri()
        ? new GlobalMouseSource({ container })
        : new WindowMouseSource({ container });
      offMouse = mouse.subscribe();
      const clock = () => inspect?.time ?? performance.now() / 1000 + (inspect?.offset ?? 0);
      let director = new Director(snapshot(), inspect ? () => 0.5 : Math.random);
      if (inspect)
        inspect.reset = () => {
          director = new Director(snapshot(), () => 0.5);
        };
      offStore = useAssistantStore.subscribe((s, prev) => {
        if (!enabled.current) return;
        const t = clock();
        if (s.avatarMotion && prev.avatarMotion !== s.avatarMotion) director.cue(s.avatarMotion, t);
        if (s.avatarOverlay && prev.avatarOverlay !== s.avatarOverlay) {
          const duration = (s.avatarOverlay.expiresAt - Date.now()) / 1000;
          if (duration > 0) director.cue({ name: s.avatarOverlay.name, duration }, t);
        }
        if (s.avatarTouch && prev.avatarTouchAt !== s.avatarTouchAt) {
          const touch = s.avatarTouch;
          if (touch.kind === "wave") director.cue({ name: "wave" }, t);
          else director.touch(touch.lean_amount * 7, touch.duration_ms / 1000, t);
        }
        if (s.backchannelAt !== prev.backchannelAt && s.backchannelHint)
          director.backchannel(s.backchannelHint, t);
      });
      let last = -Infinity;
      function tick(ms: number, first = false) {
        if (signal.aborted || (!enabled.current && !first)) return;
        try {
          const budget = resolveRenderBudget(readRenderEnvironment(isMobileViewport()));
          const w = container.clientWidth,
            h = container.clientHeight;
          if (w && h && ms - last >= 1000 / (budget.maxFPS || 60) - 0.9) {
            last = ms;
            const resolution = Math.min(
              Math.max(budget.maxFPS ? 1 : 1.75, budget.resolution),
              2,
              Math.sqrt(4e6 / (w * h)),
            );
            const width = Math.round(w * resolution),
              height = Math.round(h * resolution);
            if (canvas.width !== width || canvas.height !== height) {
              canvas.width = width;
              canvas.height = height;
            }
            const m = mouse.snapshot(),
              rect = m.containerRect;
            const gaze: [number, number] | undefined =
              m.x !== null && m.y !== null && m.lastMoveAt > 0 && ms - m.lastMoveAt < 6000
                ? [
                    clamp(((m.x - rect.left) / w - 0.5) * 2, -1, 1),
                    clamp((0.36 - (m.y - rect.top) / h) * 2, -1, 1),
                  ]
                : undefined;
            const ctx = snapshot(gaze);
            director.preview(inspect?.expression ?? ctx.previewExpression ?? "");
            const frame = director.sample(clock(), ctx, inspect?.idle);
            if (inspect) inspect.idle = undefined;
            draw(frame, inspect?.angle ?? 0, inspect?.portrait ? "portrait" : size.current);
            if (inspect) inspect.frame = frame;
            const state = display();
            const actions = enabled.current ? frame.available : [];
            if (!state.ready || state.available.join() !== actions.join())
              update({ ready: true, available: actions, wardrobeNotice: notice });
          }
          if (enabled.current) raf = requestAnimationFrame(tick);
        } catch (e) {
          fail(e);
        }
      }
      onVisibility.current = () => {
        cancelAnimationFrame(raf);
        if (!enabled.current) {
          director.suspend();
          if (mouse instanceof GlobalMouseSource) mouse.pause();
          update({ available: [] });
          // Validate one frame even while Settings covers the model.
          if (!display().ready) tick(performance.now(), true);
        } else {
          if (mouse instanceof GlobalMouseSource) mouse.resume();
          last = -Infinity;
          raf = requestAnimationFrame(tick);
        }
      };
      onVisibility.current();
    }
    void load().catch(fail);
    return () => {
      release();
      if (display().revision === revision) update({ ready: false, available: [] });
    };
  }, [revision, entry, rigRevision, inspect]);
  return <div ref={host} aria-label="Aiko (3D)" style={{ width: "100%", height: "100%" }} />;
}
