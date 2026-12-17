import type { AvatarManifest, Live2DModelAdapter } from "./types";

/** Linear tracks extracted from the installed character, in seconds and native units. */
export interface SkeletalClip {
  seconds: number;
  loop: boolean;
  tracks: Record<string, [number, number][]>;
}

const unit = (n: number) => Math.min(1, Math.max(0, n));
const signed = (n: number) => Math.max(-1, Math.min(1, n));

function sample(keys: [number, number][], seconds: number) {
  if (!keys.length) return 0;
  let [t, v] = keys[0];
  for (let i = 1; i < keys.length; i++) {
    const [end, value] = keys[i];
    if (seconds < end) return v + (value-v) * unit((seconds-t)/(end-t));
    t = end;
    v = value;
  }
  return v;
}

/**
 * Renderer boundary for the private Alexia skeleton. Keep event ownership,
 * priority and deadlines in AvatarEngine. No renderer or asset dependencies.
 */
export class SkeletalAvatarAdapter implements Live2DModelAdapter {
  private readonly persistent: Record<string, number> = Object.create(null);
  private readonly pulses = new Map<string, number>();
  private writes?: Record<string, number>;
  private readonly listeners = new Set<() => void>();
  private selected = "";
  private gaze = [0, 0];
  private active?: { name: string; clip: SkeletalClip; start: number; priority: number };

  constructor(
    private readonly profile: Pick<AvatarManifest, "expression_params" | "motions">,
    private readonly clips: Record<string, SkeletalClip>,
    private readonly now = () => performance.now(),
  ) {}

  setParam(id: string, value: number) {
    if (Number.isFinite(value)) (this.writes ?? this.persistent)[id] = value;
  }

  getParam(id: string) {
    return this.writes?.[id] ?? this.persistent[id];
  }

  setOverlayParam(id: string, value: number) {
    if (value && Number.isFinite(value)) this.pulses.set(id, value);
    else this.pulses.delete(id);
  }

  focus(x: number, y: number) {
    this.gaze = [signed(x), signed(y)];
  }

  expression(name: string) {
    if (Object.hasOwn(this.profile.expression_params ?? {}, name)) this.selected = name;
  }

  resetExpression() { this.selected = ""; }

  onBeforeModelUpdate(listener: () => void) {
    this.listeners.add(listener);
    return () => { this.listeners.delete(listener); };
  }

  motion(group: string, index?: number, priority = 2) {
    const refs = this.profile.motions[group];
    if (!refs?.length) return;
    const name = refs[index ?? Math.floor(Math.random()*refs.length)]?.name;
    if (!name || !Object.hasOwn(this.clips, name)) return;
    const start = this.now();
    const old = this.active;
    if (old && !old.clip.loop && priority < 3 && priority <= old.priority &&
        start - old.start < old.clip.seconds * 1000) return;
    this.active = { name, clip: this.clips[name], start, priority };
  }

  /** Call exactly once per rendered frame, after tier 3 and before skinning. */
  sampleFrame() {
    const raw: Record<string, number> = Object.assign(Object.create(null), this.persistent);
    for (const binding of this.profile.expression_params?.[this.selected] ?? []) {
      const id = binding.param_id;
      raw[id] = (raw[id] ?? 0) + binding.on_value;
    }
    this.writes = raw;
    try {
      for (const listener of this.listeners) listener();
    } finally {
      this.writes = undefined;
    }
    if (this.active) {
      const { start, clip } = this.active;
      const t = (this.now() - start) / 1000;
      if (!clip.loop && t >= clip.seconds) this.active = undefined;
      else for (const [id, keys] of Object.entries(clip.tracks)) {
        raw[id] = (raw[id] ?? 0) + sample(keys, clip.loop ? t % clip.seconds : t);
      }
    }
    // AmbientBody continuously writes blush, sweat and the first tail joint.
    // Keep an explicit pulse visible until OverlayChannel releases it.
    const p = (id: string) => this.pulses.get(id) ?? raw[id] ?? 0;
    const fraction = (n: number) => unit(p("Param"+n) / 30);
    const speak = unit(p("ParamMouthOpenY"));
    const pajamas = fraction(16) >= .5;
    const dizzy = fraction(56) >= .5 && fraction(56) >= fraction(55);
    const grin = fraction(54) >= .5 && speak < .02;
    return {
      expression: this.selected,
      motion: this.active?.name,
      outfit: !pajamas ? "day" : fraction(17) >= .5 ? "pajamas" : "pajamas_hooded",
      gaze: [signed(this.gaze[0]+p("ParamEyeBallX")), signed(this.gaze[1]+p("ParamEyeBallY"))],
      blink: [unit(1-(raw.ParamEyeLOpen ?? 1)), unit(1-(raw.ParamEyeROpen ?? 1))],
      face: {
        Speak: grin ? 0 : speak, Grin: Number(grin),
        Blush: fraction(58), Sweat: fraction(44), Tears: fraction(59),
        Shadow: fraction(57), Question: fraction(43),
        Stars: Number(!dizzy && fraction(55) >= .5), Dizzy: Number(dizzy),
        "Violet L": dizzy ? 0 : fraction(62), "Violet R": dizzy ? 0 : fraction(63),
      },
      props: { candy: fraction(60), glasses: fraction(64), shades: fraction(11) },
      folded: pajamas ? 0 : fraction(61),
      head: [-p("ParamAngleY"), -p("ParamAngleZ"), p("ParamAngleX")],
      body: [-p("ParamBodyAngleY"), -p("ParamBodyAngleZ"), p("ParamBodyAngleX")],
      breath: unit(p("ParamBreath")),
      idlePhase: fraction(27)*3,
      ears: [p("Param15"),p("Param18"),p("Param13"),p("Param14")],
      tail: Array.from({ length: 5 }, (_, i) => p("Param_Angle_Rotation_"+(i+1)+"_ArtMesh202")),
    };
  }
}
