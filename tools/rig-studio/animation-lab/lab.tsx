import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { Live2DAvatar } from "@/features/avatar/Live2DAvatar";
import { useAssistantStore as store } from "@/store";
import {
  selectRenderer,
  display,
  reducedMotion,
  useDisplay,
  update,
  rigSource,
} from "@/avatar/display";
import { RendererSettings } from "@/avatar/RendererSettings";
import {
  facialCues,
  everydayCues,
  isFacialCue,
  hints,
  legacyExpressions,
  overlays,
  motionNames,
  poses,
} from "@/avatar/catalogue";
import { standingHabits } from "@/avatar/standingIdles";
import { seatedHabits } from "@/avatar/seatedIdles";
import type { Inspection } from "@/avatar/NativeAvatar";
import type { AvatarProfile, ResolvedOutfit, BackchannelHint } from "@/types";
import "./lab.css";

const params = new URLSearchParams(location.search);
const bundled = params.has("bundled");
const response = await fetch(bundled ? "/api/avatar" : "/profile.json").then((r) => r.json());
const profile: AvatarProfile = bundled ? response.avatar : response;
profile.settings = {
  scale_multiplier: 1,
  expressiveness: 1,
  auto_outfit: "day",
  accessory_state: {},
};
for (const key of Object.keys(legacyExpressions)) profile.reaction_mapping["test_" + key] = key;
profile.loaded = true;
profile.resolved_outfit = "day";
const local = bundled || params.has("settings");
const inspect: Inspection = {
  angle: 0,
  asset: local ? undefined : async () => (await fetch("/preview.json")).json(),
};
const touches: Record<string, [number, number]> = {
  wave: [0, 1500],
  poke: [0.2, 800],
  boop: [0.3, 800],
  nudge: [0.2, 1000],
  high_five: [0.5, 1200],
  hug: [0.8, 2500],
  head_pat: [0.6, 2000],
  cuddle: [1, 3000],
};
const phrases: Record<string, [string, string]> = {
  question: ["What do you think we should do next?", "curious"],
  compare: ["We can either take the train or go on foot.", "neutral"],
  explain: ["First we follow the path, then we turn left.", "neutral"],
  thanks: ["Thank you for staying with me.", "warm"],
  delight: ["We did it! Look at that!", "excited"],
  reassure: ["It's okay. Take your time.", "gentle"],
  stop: ["", "neutral"],
};
const idleHabits = [...standingHabits, ...seatedHabits];
const options = {
  speech: Object.keys(phrases),
  renderer: ["3d", "2d"],
  camera: ["full", "portrait"],
  motion: motionNames,
  idle: idleHabits.map<string>((h) => h.name),
  overlay: overlays,
  expression: ["neutral", ...Object.keys(legacyExpressions)],
  reaction: ["neutral", ...Object.keys(profile.reaction_affect_targets ?? {})],
  state: [
    "awake",
    "listening",
    "hearing",
    "pause_in_speech",
    "thinking",
    "typing",
    "reading",
    "stretching",
    "making_tea",
    "tired",
    "sleep",
    "talk",
  ],
  backchannel: Object.keys(hints),
  touch: Object.keys(touches),
  outfit: ["day", "pajamas", "pajamas_hooded"],
  accessory: [
    "eyeglasses",
    "head_sunglasses",
    "crossed_arms",
    "lollipop",
    "left_purple",
    "right_purple",
    "both_purple",
    "default",
  ],
};
let counter = 0;
function reset() {
  inspect.idle = undefined;
  inspect.expression = "";
  inspect.angle = 0;
  inspect.portrait = false;
  inspect.offset = -performance.now() / 1000;
  inspect.time = undefined;
  update({ pinned: undefined, ...(!local && { motion: "system" as const }) });
  store.setState({
    avatar: profile,
    avatarMotion: null,
    avatarOverlay: null,
    ttsState: "idle",
    ttsText: "",
    audioAmplitude: 0,
    voiceMode: "off",
    currentPartial: "",
    audioLevel: 0,
    turnInProgress: false,
    composing: false,
    avatarCovered: false,
    liveEmbodiment: null,
    sleep: null,
    reaction: "neutral",
    mood: { label: "content", intensity: 0.5, valence: 0, arousal: 0.4 },
    moodMistEnabled: false,
  });
  inspect.reset?.();
}
reset();
if (!local) selectRenderer(true, false);
function command(kind: string, value: string) {
  const s = store.getState(),
    now = Date.now();
  if (kind === "reset") {
    reset();
    return;
  }
  if (kind === "covered") {
    s.setAvatarCovered(value === "on");
    return;
  }
  if (kind === "arousal" || kind === "valence") {
    const n = Number(value);
    if (!Number.isFinite(n)) throw Error("Expected a finite mood value");
    s.setMood({ ...s.mood, [kind]: Math.min(1, Math.max(kind === "arousal" ? 0 : -1, n)) });
    return;
  }
  if (kind === "angle") {
    inspect.angle = Math.min(180, Math.max(-180, Number(value) || 0));
    return;
  }
  if (kind === "pause") {
    const t = performance.now() / 1000;
    if (value === "on") inspect.time ??= t + (inspect.offset ?? 0);
    else if (inspect.time !== undefined) {
      inspect.offset = inspect.time - t;
      inspect.time = undefined;
    }
    return;
  }
  if (kind === "step") {
    inspect.time =
      (inspect.time ?? performance.now() / 1000 + (inspect.offset ?? 0)) +
      Math.max(0, Math.min(10, +value || 0));
    if (s.ttsState === "speaking")
      store.setState({ audioAmplitude: 0.4 + 0.32 * Math.sin(inspect.time * 15) });
    return;
  }
  if (kind === "reduced") {
    update({ motion: value === "on" ? "reduced" : "full" });
    return;
  }
  if (!Object.hasOwn(options, kind) || !options[kind as keyof typeof options].includes(value))
    throw Error("Unknown lab action");
  if (kind === "idle") {
    if (!inspect.frame?.moment.canPreview) throw Error("Wait for a quiet moment");
    const choices = inspect.frame.current === "stand" ? standingHabits : seatedHabits;
    const idle = choices.find((h) => h.name === value);
    if (!idle) throw Error("Choose an idle for the current pose");
    inspect.idle = idle.name;
    return;
  }
  if (kind === "camera") inspect.portrait = value === "portrait";
  if (kind === "renderer") {
    inspect.frame = undefined;
    inspect.portrait = false;
    selectRenderer(value === "3d", false);
  }
  if (kind === "reaction") {
    inspect.expression = "";
    store.setState({ reaction: value });
  }
  if (kind === "expression") {
    inspect.expression = value;
    if (rigSource(profile, display().mode, !local) === "live")
      store.setState({ reaction: value === "neutral" ? "neutral" : "test_" + value });
  }
  if (kind === "motion") {
    if (poses.includes(value) && !display().available.includes(value))
      throw Error("Unavailable in this pose");
    const index = profile.motions.Tap.findIndex((m) => m.name === value);
    s.setAvatarMotion({
      name: value,
      group: index >= 0 ? "Tap" : value === "dh" ? "default" : "native",
      index: Math.max(index, 0),
      priority: "force",
      firedAt: now + counter++,
    });
  }
  if (kind === "overlay") s.setAvatarOverlay({ name: value, expiresAt: now + 1500 });
  if (kind === "outfit")
    store.setState({ avatar: { ...s.avatar!, resolved_outfit: value as ResolvedOutfit } });
  if (kind === "backchannel")
    store.setState({ backchannelHint: value as BackchannelHint, backchannelAt: now + counter++ });
  if (kind === "touch")
    store.setState({
      avatarTouchAt: now + counter++,
      avatarTouch: {
        kind: value,
        label: value,
        emoji: "",
        overlays: [],
        lean_amount: touches[value][0],
        duration_ms: touches[value][1],
      },
    });
  if (kind === "speech") {
    const [ttsText, reaction] = phrases[value];
    inspect.expression = "";
    store.setState({
      ttsText,
      reaction,
      ttsState: ttsText ? "speaking" : "idle",
      audioAmplitude: ttsText ? 0.54 : 0,
    });
  }
  if (kind === "state")
    store.setState({
      voiceMode: ["listening", "hearing", "pause_in_speech"].includes(value)
        ? "listening"
        : value === "thinking"
          ? value
          : "off",
      currentPartial: value === "hearing" || value === "pause_in_speech" ? "Example" : "",
      audioLevel: value === "hearing" ? 0.24 : 0,
      turnInProgress: value === "thinking",
      composing: value === "typing",
      reaction: value === "tired" ? "tired" : s.reaction === "tired" ? "neutral" : s.reaction,
      sleep:
        value === "sleep"
          ? {
              status: "asleep",
              generation: 1,
              entered_at: "",
              updated_at: "",
              duration_seconds: 0,
              current_episode_id: null,
              sleep_kind: null,
              reason_code: "lab",
              reason_text: "",
              interruption_count: 0,
              episode: null,
            }
          : null,
      ttsState: value === "talk" ? "speaking" : "idle",
      ttsText: "",
      audioAmplitude: value === "talk" ? 0.6 : 0,
      liveEmbodiment:
        value === "stretching" || value === "making_tea"
          ? {
              world_activity: value,
              world_posture: "standing",
              attention_target: "",
              plan: null,
            }
          : value === "reading"
            ? {
                world_activity: "reading",
                world_posture: "sitting",
                attention_target: "book",
                plan: null,
              }
            : null,
    });
  if (kind === "accessory") {
    const next = { ...s.avatar?.settings.accessory_state };
    if (value.endsWith("purple") || value === "default") next.eye_color = value;
    else next[value] = !next[value];
    s.setAvatarSettings({ accessory_state: next });
  }
}
function status() {
  const s = display();
  return {
    renderer: s.ready ? "3d" : "2d",
    ready: s.ready,
    error: s.error,
    covered: store.getState().avatarCovered,
    reduced: reducedMotion(s),
    available: s.available,
    frame: s.ready ? inspect.frame : null,
    mood: store.getState().mood,
    angle: inspect.angle,
    camera: inspect.portrait ? "portrait" : "full",
    paused: inspect.time !== undefined,
  };
}
// This entry point exists only on the isolated static origin.
Object.assign(window, { animationLab: { command, status, options } });
function Lab() {
  const view = useDisplay();
  const avatar = store((s) => s.avatar)!;
  const mood = store((s) => s.mood);
  const [, refresh] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => {
      refresh((x) => x + 1);
      if (store.getState().ttsState === "speaking" && inspect.time === undefined)
        store.setState({ audioAmplitude: 0.4 + 0.32 * Math.sin(performance.now() * 0.015) });
    }, 80);
    return () => clearInterval(timer);
  }, []);
  const frame = inspect.frame;
  const buttons = (kind: string, names: string[]) =>
    names.map((name) => (
      <button
        key={name}
        onClick={() => command(kind, name)}
        disabled={
          kind === "idle"
            ? !frame?.moment.canPreview
            : kind === "motion" && poses.includes(name) && !view.available.includes(name)
        }
        aria-pressed={kind === "renderer" ? (view.mode !== "2d") === (name === "3d") : undefined}
      >
        {name === "2d"
          ? "Live2D"
          : name === "3d"
            ? "3D"
            : kind === "expression" && legacyExpressions[name]
              ? legacyExpressions[name].replaceAll("_", " ") + " · " + name
              : name.replaceAll("_", " ")}
      </button>
    ));
  return (
    <main>
      <section id="stage">
        <Live2DAvatar manifest={avatar} inspect={inspect} />
      </section>
      <aside>
        <header>
          <small>AIKO / LOCAL STUDIO</small>
          <h1>Motion lab</h1>
          {local ? <RendererSettings manifest={profile} /> : buttons("renderer", options.renderer)}
          <button onClick={reset}>Reset</button>
          <p role="status">
            {view.error ||
              (view.mode === "2d"
                ? "Live2D"
                : view.ready
                  ? [
                      frame?.current,
                      frame?.route ? "moving" : frame?.idle,
                      frame?.facial?.name ||
                        frame?.arm ||
                        frame?.gesture?.kind ||
                        frame?.motion ||
                        frame?.moment.name ||
                        frame?.expression,
                      ...(frame?.active ?? []),
                    ]
                      .filter(Boolean)
                      .join(" · ")
                  : "Loading the rig…")}
          </p>
        </header>
        {view.ready && (
          <>
            <label className="orbit">
              Camera angle <output>{inspect.angle}°</output>
            </label>
            <input
              aria-label="Orbit"
              type="range"
              min="-180"
              max="180"
              value={inspect.angle}
              onChange={(e) => command("angle", e.target.value)}
            />
            <button onClick={() => command("pause", inspect.time === undefined ? "on" : "off")}>
              {inspect.time === undefined ? "Pause" : "Resume"}
            </button>
            <button onClick={() => command("step", String(1 / 24))}>+1 frame</button>
            <button onClick={() => command("step", "0.5")}>+0.5 s</button>
            <button
              aria-pressed={reducedMotion(view)}
              onClick={() => command("reduced", reducedMotion(view) ? "off" : "on")}
            >
              Reduce motion
            </button>
          </>
        )}
        <section>
          <h2>Facial expressions</h2>
          {view.ready && (
            <button
              aria-pressed={!!inspect.portrait}
              onClick={() => command("camera", inspect.portrait ? "full" : "portrait")}
            >
              Face close-up
            </button>
          )}
          {buttons(
            "motion",
            facialCues.filter((name) => !everydayCues.some((key) => key === name)),
          )}
        </section>
        {view.ready && (
          <section>
            <h2>Mood preview</h2>
            {(["arousal", "valence"] as const).map((field) => (
              <div key={field}>
                <label className="orbit" htmlFor={field}>
                  {field === "arousal" ? "Arousal" : "Valence"}{" "}
                  <output>{mood[field].toFixed(2)}</output>
                </label>
                <input
                  id={field}
                  type="range"
                  min={field === "arousal" ? 0 : -1}
                  max="1"
                  step="0.05"
                  value={mood[field]}
                  onChange={(e) => command(field, e.target.value)}
                />
              </div>
            ))}
          </section>
        )}
        <section>
          <h2>Everyday reactions</h2>
          {buttons("motion", [...everydayCues])}
        </section>
        {view.ready && (
          <section>
            <h2>{frame?.current === "stand" ? "Standing idles" : "Seated idles"}</h2>
            {buttons(
              "idle",
              (frame?.current === "stand" ? standingHabits : seatedHabits).map((h) => h.name),
            )}
            {!frame?.moment.canPreview && <p>Let Aiko settle and move the cursor off the stage.</p>}
          </section>
        )}
        {[
          "motion",
          "state",
          "speech",
          "outfit",
          "overlay",
          "reaction",
          "expression",
          "accessory",
          "touch",
          "backchannel",
        ].map((k) => (
          <section key={k}>
            <h2>{k}</h2>
            {buttons(
              k,
              k === "motion"
                ? options.motion.filter((name) => !isFacialCue(name))
                : options[k as keyof typeof options],
            )}
          </section>
        ))}
        <p>Simulated events only. No chat connection or microphone.</p>
      </aside>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<Lab />);
