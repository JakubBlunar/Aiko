import { clamp, ease, type FacialCue } from "./catalogue";

// Paired values are Aiko's left, then right. The gaze leads the head and can
// come home before the rest of the face settles.
const duration = {
  bashful: 3.45,
  skeptical: 2.9,
  pout: 2.85,
  beam: 2.65,
  awestruck: 2.95,
  smirk: 2.7,
  relieved: 3.4,
  playful_wink: 2.45,
  side_eye: 3.1,
  oops: 2.86,
  all_ears: 3.15,
  sympathy: 3.6,
  aha: 3.02,
  little_shrug: 2.91,
  cheer_on: 3.16,
  grateful: 3.65,
  gentle_no: 2.92,
  peace_sign: 3.12,
  pinky_promise: 3.52,
};
// Reserve the arms before the lift starts and through an interrupted release.
export const handCues = {
  point: { cue: "aha", side: -1 },
  shrug: { cue: "little_shrug", side: 0 },
  cheer: { cue: "cheer_on", side: 0 },
  heart: { cue: "grateful", side: -1 },
  decline: { cue: "gentle_no", side: 1 },
  peace: { cue: "peace_sign", side: 1 },
  promise: { cue: "pinky_promise", side: 1 },
} as const satisfies Record<string, { cue: FacialCue; side: -1 | 0 | 1 }>;
export type HandAccent = keyof typeof handCues;
export const handAccents = Object.keys(handCues) as HandAccent[];
export function reservesHands(p: Performance) {
  return handAccents.some((k) => p.name === handCues[k].cue || p[k] > 0);
}

function pose(name: FacialCue, t: number) {
  const pulse = (a: number, b: number, c: number, d: number) =>
    ease((t - a) / (b - a)) * ease((d - t) / (d - c));
  const away = pulse(0, 0.24, 1.12, 1.85);
  const trail = ease((t - 0.05) / 0.55);
  const p = {
    brow: [0, 0],
    lift: [0, 0],
    lid: [0, 0],
    ears: [0, 0],
    pitch: 0,
    tilt: 0,
    turn: 0,
    x: 0,
    y: 0,
    lean: 0,
    point: 0,
    shrug: 0,
    cheer: 0,
    heart: 0,
    decline: 0,
    peace: 0,
    promise: 0,
    beat: 0,
    wink: 0,
    Sweat: 0,
    close: 0,
    open: 0,
    Smile: 0,
    Frown: 0,
    Blush: 0,
    Stars: 0,
    Arc: 0,
    Smirk: 0,
    Purse: 0,
    Puff: 0,
  };
  switch (name) {
    case "bashful":
      p.Blush = 1;
      p.Smile = 0.62;
      p.lid = [0.28 * away, 0.28 * away];
      p.brow = [-0.6, -0.52];
      p.pitch = trail * (4 + 5 * away);
      p.turn = -7 * away;
      p.tilt = 5 * trail;
      p.x = -0.64 * away;
      p.y = -0.83 * away + 0.32 * pulse(1.34, 1.96, 2.38, 3.2);
      p.ears = [15 * trail, 10 * trail];
      break;
    case "skeptical":
      p.brow = [-0.2, 0.85];
      p.lift = [1, -0.38];
      p.lid = [-0.12, 0.78];
      p.Frown = 0.64;
      p.Purse = 0.3;
      p.tilt = -7 * trail;
      p.turn = 5 * trail;
      p.x = -0.38 * trail;
      p.ears = [-14, 12];
      break;
    case "pout":
      p.brow = [0.94, 0.94];
      p.lift = [-0.24, -0.24];
      p.lid = [0.28, 0.28];
      p.Purse = 1;
      p.Puff = pulse(0.1, 0.6, 1.65, 2.5);
      p.Frown = 0.94;
      p.Blush = 0.63;
      p.pitch = -4 * trail;
      p.turn = 10 * trail;
      p.x = 0.7 * away;
      p.ears = [14, 16];
      break;
    case "beam":
      p.Smile = 1.38;
      p.Blush = 0.78;
      p.close = pulse(0.08, 0.38, 1.65, 2.08);
      p.Arc = p.close;
      p.lift = [0.4, 0.4];
      p.pitch = -5 * pulse(0.1, 0.46, 0.54, 1.1) + 2 * trail;
      p.tilt = -5 * trail;
      p.ears = [-11, -11];
      break;
    case "awestruck":
      p.lift = [1, 1];
      p.lid = [-0.32, -0.32];
      p.open = 0.54 * pulse(0.12, 0.54, 1.23, 2.31);
      p.Purse = 0.8;
      p.Stars = 0.58 * pulse(0.22, 0.6, 1.6, 2.42);
      p.y = 0.44 * away;
      p.pitch = -7 * trail;
      p.ears = [-15, -15];
      break;
    case "smirk":
      p.brow = [-0.3, 0.5];
      p.lift = [0.78, 0.04];
      p.lid = [0.61, 0.39];
      p.Smirk = 1.75;
      p.x = 0.47 * away;
      p.turn = -7 * trail;
      p.pitch = -3 * trail;
      p.tilt = 4 * trail;
      p.ears = [-9, 6];
      break;
    case "playful_wink": {
      const wink = pulse(0.36, 0.56, 1.15, 1.43);
      p.wink = wink;
      p.Blush = 0.46;
      p.Smirk = 1.42;
      p.Smile = 0.36;
      p.lift = [-0.25 * wink, 0.8];
      p.lid = [0, -0.14];
      p.tilt = 9 * pulse(0.1, 0.65, 1.2, 2);
      p.turn = -4 * trail;
      p.ears = [11 * wink, -9 - 8 * pulse(0.25, 0.55, 0.63, 1.07)];
      break;
    }
    case "side_eye": {
      // Hold the deadpan look just long enough, then let the smile slip.
      const glance = pulse(0.1, 0.34, 1.35, 1.74);
      const crack = ease((t - 1.42) / 0.55);
      p.x = -0.98 * glance;
      p.y = 0.35 * glance;
      p.lid = [0.62 - 0.26 * crack, 0.7 - 0.32 * crack];
      p.lift = [0.63, 0.02];
      p.turn = 9 * trail * (1 - crack);
      p.tilt = -4 * crack;
      p.Frown = 0.25 * (1 - crack);
      p.Smirk = 1.5 * crack;
      p.ears = [7, -8 * glance];
      break;
    }
    case "oops": {
      const wince = pulse(0.19, 0.46, 0.91, 1.32);
      p.brow = [-0.85, -0.95];
      p.close = wince;
      p.lid = [0.35, 0.2];
      p.Sweat = 0.85 * pulse(0.25, 0.59, 1.45, 2.1);
      p.Blush = 0.62;
      p.x = 0.69 * pulse(0.85, 1.28, 1.84, 2.36);
      p.Smile = 0.57;
      p.open = 0.34 * wince;
      p.pitch = 6 * wince;
      p.tilt = -8 * trail;
      p.ears = [17 * trail, 22 * trail];
      break;
    }
    case "all_ears": {
      const tip = pulse(0.12, 0.78, 1.67, 2.55);
      p.brow = [-0.34, -0.16];
      p.lift = [1, 0.72];
      p.lid = [-0.16, -0.16];
      p.lean = 4.5 * tip;
      p.pitch = -5 * tip;
      p.tilt = 11 * tip;
      p.open = 0.23 * tip;
      p.Purse = 0.54;
      p.ears = [-15 * trail, -12 + 10 * pulse(0.46, 0.61, 0.68, 0.92)];
      break;
    }
    case "sympathy": {
      const nod = pulse(0.55, 1.15, 1.24, 2.12);
      p.brow = [-1, -1];
      p.lift = [-0.35, -0.28];
      p.lid = [0.24, 0.24];
      p.y = 0.19 * nod;
      p.Frown = 0.6 * (1 - ease(t - 1.18));
      p.Smile = 0.46 * ease(t - 1.18);
      p.close = pulse(1.12, 1.4, 1.56, 1.98);
      p.pitch = 5.5 * nod;
      p.lean = 2.2 * trail;
      p.tilt = -6 * trail;
      p.ears = [18 * trail, 15 * trail];
      break;
    }
    case "aha": {
      const spark = pulse(0.29, 0.57, 0.95, 1.72);
      p.close = pulse(0.12, 0.27, 0.32, 0.45);
      p.x = -0.48 * (1 - trail);
      p.y = 0.45 * (1 - trail);
      p.lift = [0.97 * spark, 0.97 * spark];
      p.lid = [-0.3 * spark, -0.3 * spark];
      p.pitch = -5 * spark + 3 * pulse(1.2, 1.46, 1.54, 1.9);
      p.open = 0.48 * spark;
      p.Smile = 0.9 * ease((t - 0.52) / 0.65);
      p.ears = [-15 * spark, -15 * spark];
      p.point = pulse(0.22, 0.96, 1.85, 2.69);
      p.beat = spark;
      break;
    }
    case "little_shrug":
      p.shrug = pulse(0.04, 0.77, 1.62, 2.53);
      p.brow = [-0.82, -0.6];
      p.lift = [0.42, 0.84];
      p.lid = [0.18, 0.36];
      p.x = 0.54 * away;
      p.y = 0.34 * away;
      p.Purse = 0.34;
      p.Smirk = 0.92;
      p.ears = [-7, 13];
      p.tilt = -8 * trail;
      break;
    case "cheer_on": {
      const bounce = pulse(0.52, 0.9, 0.95, 1.26) + 0.7 * pulse(1.31, 1.61, 1.66, 1.98);
      p.cheer = pulse(0.03, 0.68, 1.91, 2.82);
      p.beat = bounce;
      p.brow = [0.57, 0.57];
      p.lift = [0.36, 0.36];
      p.Smile = 1.27;
      p.Blush = 0.63;
      p.open = 0.55 * bounce;
      p.pitch = 4 * bounce;
      p.lean = 2.9 * trail;
      p.ears = [-10 * bounce, -10 * bounce];
      break;
    }
    case "grateful": {
      const bow = pulse(0.52, 1.24, 1.53, 2.45);
      p.heart = pulse(0.04, 0.83, 2.38, 3.29);
      p.brow = [-0.66, -0.58];
      p.close = pulse(0.66, 0.96, 1.72, 2.09);
      p.Arc = 0.67 * p.close;
      p.pitch = 12 * bow;
      p.lean = 8 * bow;
      p.tilt = -4 * ease((t - 1.7) / 0.8);
      p.y = -0.36 * bow + 0.28 * pulse(1.84, 2.13, 2.25, 2.64);
      p.Smile = 0.68 + 0.48 * ease((t - 1.54) / 0.7);
      p.Blush = 0.68;
      p.ears = [12 * bow, 15 * bow];
      break;
    }
    case "gentle_no": {
      const shake =
        pulse(0.18, 0.53, 0.58, 0.96) -
        0.8 * pulse(0.58, 0.98, 1, 1.42) +
        0.36 * pulse(1.04, 1.43, 1.49, 1.94);
      p.decline = pulse(0.05, 0.78, 1.66, 2.55);
      p.beat = shake;
      p.turn = 12 * shake;
      p.x = -0.35 * shake;
      p.close = pulse(0.31, 0.58, 0.95, 1.27);
      p.tilt = 5 * ease((t - 1.13) / 0.74);
      p.brow = [-0.7, -0.58];
      p.lift = [0.35, 0.05];
      p.Smile = 0.32 + 0.46 * ease(t - 1.09);
      p.ears = [8 + 5 * shake, 8 - 5 * shake];
      break;
    }
    case "peace_sign": {
      const pop = pulse(0.46, 0.85, 0.9, 1.36);
      p.peace = pulse(0.03, 0.78, 1.97, 2.85);
      p.beat = pop;
      p.tilt = 8 * p.peace;
      p.pitch = -4 * pop;
      p.wink = pulse(0.64, 0.86, 1.32, 1.6);
      p.Smile = 1.24;
      p.Blush = 0.52;
      p.lift = [-0.24 * p.wink, 0.58];
      p.ears = [-14 * pop, -9 * trail];
      break;
    }
    case "pinky_promise": {
      const offer = pulse(0.72, 1.32, 2.05, 2.64);
      p.promise = pulse(0.04, 0.86, 2.23, 3.18);
      p.beat = offer;
      const glance = pulse(0.28, 0.65, 0.78, 1.21);
      p.x = 0.42 * glance;
      p.y = -0.72 * glance;
      p.pitch = 6 * glance + 5 * pulse(1.48, 1.77, 1.8, 2.15);
      p.lean = 5 * offer;
      p.tilt = -6 * offer;
      p.Smile = 0.52 + 0.68 * offer;
      p.brow = [-0.48, -0.28];
      p.lift = [0.34, 0.63];
      p.ears = [-6 * offer, 8 * offer];
      break;
    }
    case "relieved": {
      const release = pulse(0.2, 1.18, 1.6, 3);
      p.brow = [-0.76, -0.76];
      p.close = pulse(0.22, 0.64, 1.95, 2.68);
      p.open = 0.32 * pulse(0.38, 0.76, 1.05, 1.85);
      p.Smile = 0.76 * ease(t - 0.72);
      p.pitch = -3 + 11 * release;
      p.ears = [13 * release, 13 * release];
      break;
    }
  }
  return p;
}

type Shape = ReturnType<typeof pose>;
type Performance = Shape & { name: FacialCue; weight: number };
type Clip = { name: FacialCue; start: number; previous?: Performance };
export class Expressions {
  private clip?: Clip;

  clear() {
    this.clip = undefined;
  }

  get active() {
    return !!this.clip;
  }

  start(name: FacialCue, now: number) {
    this.clip = { name, start: now, previous: this.sample(now) };
  }

  sample(now: number): Performance | undefined {
    if (!this.clip) return;
    const { name, start, previous } = this.clip;
    const t = now - start;
    if (t >= duration[name]) {
      this.clip = undefined;
      return;
    }
    const p = pose(name, t);
    const attack = ease(t / (name === "relieved" ? 0.52 : 0.32));
    const weight = attack * ease((duration[name] - t) / 0.69);
    // Retain a single snapshot, even for rapid interruptions.
    const blend = (v: number, old = 0) => v * weight + old * (1 - attack);
    // A replacement look can change faster than a raised arm can lower.
    const armFade = ease(t / 0.74);
    for (const k of Object.keys(p) as (keyof Shape)[]) {
      if (k === "ears" || k === "brow" || k === "lift" || k === "lid") {
        p[k] = p[k].map((v, i) => blend(v, previous?.[k][i]));
      } else if (previous && (k in handCues || k === "beat")) {
        p[k] = previous[k] * (1 - armFade) + p[k] * weight * armFade;
      } else p[k] = blend(p[k], previous?.[k]);
    }
    return { ...p, name, weight: blend(1, previous?.weight) };
  }
}

export function applyExpression(face: Record<string, number>, p: Performance, speaking: boolean) {
  const keep = 1 - p.weight;
  for (const key of [
    "Grin",
    "Frown",
    "Brow",
    "Sleepy",
    "Shadow",
    "Tears",
    "Dizzy",
    "Question",
    "Sweat",
    "Stars",
    "Blush",
  ]) {
    if (face[key]) face[key] *= keep;
  }
  for (const key of [
    "Frown",
    "Stars",
    "Blush",
    "Sweat",
    "Arc",
    "Smirk",
    "Purse",
    "Puff",
  ] as const) {
    face[key] = (face[key] || 0) + p[key];
  }
  if (speaking || face.candy) {
    face.Purse *= 0.18;
    face.Puff *= 0.28;
  } else {
    // Silent expressions such as surprise still open the whole jaw.
    face.Speak = Math.max(face.Speak, p.open);
    face.Chin = Math.max(face.Chin, p.open);
  }
}

// Build local offsets once from the rest mesh. Keep the waterline, lash tips
// and lid on the same arc, and reuse the authored smile on just one side.
export function expressionDeltas(
  base: Float32Array,
  delta: (readonly [string, Float32Array])[],
  blush: boolean,
) {
  const blink = delta.find(([k]) => k === "Blink");
  if (blink) {
    const arc = new Float32Array(blink[1].length);
    for (let i = 0, j = 0; i < arc.length; i += 3, j += 17) {
      const u = clamp((Math.abs(base[j]) - 0.024) / 0.043);
      arc[i + 2] = 0.008 * Math.sin(Math.PI * u);
    }
    delta.push(["Arc", arc]);
  }
  const smile = delta.find(([k]) => k === "Smile");
  if (!smile && !blush) return;
  const smirk = smile?.[1].slice();
  const puff = new Float32Array((base.length / 17) * 3),
    purse = new Float32Array(puff.length);
  for (let i = 0, j = 0; i < puff.length; i += 3, j += 17) {
    const x = base[j],
      y = base[j + 1],
      z = base[j + 2];
    const side = ease((x + 0.01) / 0.02);
    if (smirk) for (let k = 0; k < 3; k++) smirk[i + k] *= side;
    const lip =
      ease((0.036 - Math.abs(x)) / 0.021) *
      ease((0.021 - Math.abs(z - 1.63)) / 0.013) *
      ease((-0.085 - y) / 0.013);
    if (smirk) smirk[i] += 0.002 * lip;
    purse[i] = -0.4 * x * lip;
    purse[i + 1] = -0.003 * lip;
    const cheek =
      Math.exp(-(((Math.abs(x) - 0.049) / 0.023) ** 2 + ((z - 1.637) / 0.022) ** 2)) *
      ease(-y / 0.055);
    puff[i] = Math.sign(x) * 0.006 * cheek;
    puff[i + 1] = -0.004 * cheek;
  }
  if (smirk) delta.push(["Smirk", smirk]);
  // The separate blush layer sits just above the skin.
  delta.push(["Purse", purse], ["Puff", puff]);
}
