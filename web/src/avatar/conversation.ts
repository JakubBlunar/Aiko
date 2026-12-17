import type { BackchannelHint as Hint } from "@/types";
import { clamp, ease, type Context } from "./catalogue";

type Phase = "listen" | "think" | "quiet";
const still = {
  x: 0,
  y: 0,
  pitch: 0,
  tilt: 0,
  lean: 0,
  shoulder: 0,
  ear: 0,
  brow: 0,
  lift: 0,
  smile: 0,
  frown: 0,
  blink: 0,
  ponder: 0,
  tap: 0,
};

function pulse(t: number, a: number, b: number, c: number, d: number) {
  return ease((t - a) / (b - a)) * ease((d - t) / (d - c));
}

// Short, silent responses to the existing STT hints. A hesitation belongs
// to the speaker, so leave room for them instead of starting Aiko's reply.
function acknowledge(p: typeof still, hint: Hint, t: number, side: number) {
  const beat = pulse(t, 0, 0.34, 0.42, 0.92);
  const hold = pulse(t, 0, 0.42, 0.91, 1.57);
  switch (hint) {
    case "agreement":
      p.pitch += 7 * beat + 3.2 * pulse(t, 0.56, 0.84, 0.89, 1.33);
      p.smile = 0.43 * hold;
      break;
    case "amusement":
      p.smile = 0.94 * hold;
      p.shoulder = 3.5 * (beat + 0.52 * pulse(t, 0.39, 0.65, 0.69, 1));
      p.tilt += 4 * side * hold;
      p.blink = pulse(t, 0.21, 0.42, 0.63, 0.92);
      break;
    case "surprise":
      p.pitch -= 6 * beat;
      p.lean -= 3 * beat;
      p.ear -= 14 * beat;
      p.lift += 0.92 * hold;
      break;
    case "concern":
      p.brow = -0.96 * hold;
      p.frown = 0.53 * hold;
      p.ear += 15 * hold;
      p.lean += 2.4 * hold;
      p.pitch += 4 * pulse(t, 0.22, 0.81, 0.94, 1.54);
      break;
    case "confused":
      p.tilt += 7 * side * hold;
      p.lift += 0.65 * hold;
      p.ear -= 9 * beat;
      break;
    case "disagreement":
      p.pitch -= 3 * beat;
      p.brow = -0.53 * hold;
      p.tilt -= 6 * side * hold;
      p.lean -= 2.6 * hold;
      break;
    case "thinking":
      p.pitch += 2.5 * hold;
      p.ear += 7 * hold;
      p.blink = pulse(t, 0.37, 0.58, 0.63, 0.94);
      break;
  }
}

/** Samples one conversation on the display clock. No transcript or audio is retained. */
export class Conversation {
  private phase: Phase = "quiet";
  private start = 0;
  private side = 1;
  private next = 0;
  private shift = 0;
  private hint?: { name: Hint; start: number };
  private canPonder = false;
  private ponderAfter = 0;
  private lastSound = -Infinity;
  private soundStart?: number;
  private dip = -Infinity;
  private last = still;
  private from = still;

  hear(name: Hint, now: number) {
    if (this.hint && now - this.hint.start < 1.6) return;
    this.hint = { name, start: now };
  }

  sample(now: number, ctx: Context, phase: Phase, random: () => number) {
    const stop =
      ctx.reduced ||
      ctx.sleep === "asleep" ||
      ctx.listenPosture === "hold_still" ||
      ctx.listenPosture === "give_space";
    if (stop) {
      this.phase = "quiet";
      this.hint = undefined;
      this.soundStart = undefined;
      this.dip = this.lastSound = -Infinity;
      this.start = this.next = 0;
      return (this.last = this.from = still);
    }
    if (phase !== "listen") this.hint = undefined;
    // Live voice leaves the mic open between turns. Only animate attention
    // when the app has speech evidence, not just a listening socket.
    if (
      phase === "listen" &&
      !ctx.hearing &&
      ctx.voice !== "transcribing" &&
      ctx.listenPosture !== "lean_in" &&
      !(this.hint && now - this.hint.start < 1.6)
    )
      phase = "quiet";
    if (phase !== this.phase) {
      this.phase = phase;
      this.start = this.shift = now;
      this.canPonder = phase === "think" && now >= this.ponderAfter;
      this.from = this.last;
      this.soundStart = undefined;
      this.dip = this.lastSound = -Infinity;
      if (phase !== "quiet") {
        this.side = random() < 0.5 ? -1 : 1;
        this.next = now + 4.7 + random() * 2.8;
      }
    }
    const age = now - this.start;
    if (phase === "quiet" && (age >= 0.8 || this.from === still)) return (this.last = still);
    // A longer turn gets an occasional shift of attention with a quiet
    // interval in between. Never replay a queue after a suspended frame.
    if (phase !== "quiet" && now >= this.next && (!this.hint || now - this.hint.start >= 1.6)) {
      this.side *= -1;
      this.next = now + 5.7 + random() * 3.6;
      this.shift = now;
    }
    const t = now - this.shift;
    const p = { ...still };
    const s = this.side;
    if (phase === "listen") {
      const tilt = pulse(t, 0.12, 0.91, 1.72, 3.15);
      p.tilt = 6.4 * s * tilt;
      p.lean = 1.65 * tilt;
      p.pitch = -2.4 * tilt;
      p.ear = -4 * tilt;
      p.lift = 0.24 * tilt;
      p.y = 0.09 * tilt;
      // Meter changes only time a small settling motion within confirmed
      // speech. An open mic, keyboard noise or a sustained tone cannot nod.
      if ((ctx.inputLevel ?? 0) > 0.06 && ctx.voice === "listening") {
        this.soundStart ??= now;
        this.lastSound = now;
      } else if (this.soundStart !== undefined && now - this.lastSound > 0.19) {
        if (this.lastSound - this.soundStart > 0.62 && now - this.dip > 3.4) this.dip = now;
        this.soundStart = undefined;
      }
      if (this.hint && now - this.hint.start < 1.6) {
        this.dip = -Infinity;
        acknowledge(p, this.hint.name, now - this.hint.start, s);
      } else {
        const dip = pulse(now - this.dip, 0, 0.32, 0.39, 0.88);
        p.pitch += 4.2 * dip;
        p.blink = pulse(now - this.dip, 0.06, 0.2, 0.23, 0.42);
      }
    } else if (phase === "think") {
      const search = pulse(t, 0.12, 0.49, 1.32, 1.96);
      const weigh = pulse(t, 1.66, 2.34, 3.16, 4.18);
      const glance = pulse(t, 2.14, 2.49, 2.92, 3.51);
      p.x = s * (0.86 * search - 0.33 * glance);
      p.y = 0.7 * search - 0.42 * glance;
      p.tilt = s * (5.8 * search - 3.2 * weigh);
      p.lean = -2.1 * search + 2.4 * weigh;
      p.brow = 0.38 * weigh;
      p.frown = 0.3 * weigh;
      p.lift = 0.6 * search;
      p.ear = 9 * weigh;
      p.blink = pulse(t, 1.46, 1.63, 1.68, 1.9);
      if (this.canPonder) {
        p.ponder = pulse(age, 1.06, 2.19, 3.92, 5);
        p.tap = pulse(age, 2.57, 2.85, 2.91, 3.23);
        if (p.ponder > 0.2 && now >= this.ponderAfter) this.ponderAfter = now + 15 + 10 * random();
      }
    }
    // Keep a single outgoing pose even if the user interrupts the reply.
    const gain =
      clamp(ctx.energy * (ctx.intensity === "low" ? 0.4 : ctx.intensity === "mid" ? 0.7 : 1)) *
      (ctx.lowEnergy ? 0.58 : 1);
    for (const k of Object.keys(p) as (keyof typeof p)[]) {
      const release = k === "ponder" ? 0.8 : k === "blink" ? 0.14 : 0.4;
      const weight = k === "ponder" || k === "blink" ? 1 : gain;
      const remaining = this.from[k] * (1 - ease(age / release));
      p[k] = remaining + p[k] * weight;
    }
    return (this.last = p);
  }
}
