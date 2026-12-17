import { clamp, ease, type Context } from "./catalogue";

export const speechActive = (ctx: Context) => ctx.speaking || ctx.amplitude * 1.35 > 0.015;

// An early reaction can precede playback. Let it settle before showing teeth.
// Use the utterance for ownership and the audio meter only for jaw travel:
// the output queue can still contain speech after the server sends "idle".
export class SpeechMouth {
  private grinSince?: number;
  private quietAfter = -Infinity;

  apply(now: number, ctx: Context, face: Record<string, number>) {
    face.Speak = ctx.sleep === "asleep" ? 0 : clamp(ctx.amplitude * 1.35);
    const speech = speechActive(ctx);
    if (speech) this.quietAfter = now + 0.65;
    if (
      !face.Grin ||
      speech ||
      ctx.thinking ||
      ctx.voice === "thinking" ||
      ctx.sleep === "asleep"
    ) {
      this.grinSince = undefined;
      face.Grin = 0;
      return;
    }
    this.grinSince ??= now;
    const start = Math.max(this.grinSince + 0.18, this.quietAfter);
    face.Grin *= ease((now - start) / 0.32);
    if (face.Smile) face.Smile *= 1 - face.Grin;
    if (face.Frown) face.Frown *= 1 - face.Grin;
  }
}

export function readingBook(ctx: Context) {
  return ctx.attention === "book" || /^reading(?:\s|$)/i.test(ctx.activity);
}

// Seven short fixations per line, then a quick return sweep. In the frontal
// view the reader's left is screen right. Read the left page first.
export function pageTarget(seconds: number) {
  const lineTime = seconds / 2.45;
  const line = Math.floor(lineTime) % 16;
  const t = lineTime % 1;
  const fixation = clamp(t / 0.91) * 6;
  const progress = (Math.floor(fixation) + ease((fixation % 1) * 5)) / 6;
  const start = (i: number) => (i < 8 ? 0.68 : -0.06);
  const height = (i: number) => -0.46 - 0.064 * (i % 8);
  const next = (line + 1) % 16;
  const sweep = ease((t - 0.91) / 0.09);
  return [
    (start(line) - progress * 0.62) * (1 - sweep) + start(next) * sweep,
    height(line) * (1 - sweep) + height(next) * sweep,
  ];
}

export const rubDuration = 3.6;
export class Hands {
  private lift = 0;
  private scan = 0;
  private nextRub?: number;
  private cooldown = 0;
  private rubStart?: number;
  private release?: number;
  private strength = 0;
  private lastRubTime = 0;

  get busy() {
    return this.lift > 0 || this.rubStart !== undefined;
  }

  sample(
    now: number,
    dt: number,
    options: {
      book: boolean;
      reading: boolean;
      reduced: boolean;
      tired: boolean;
      canRub: boolean;
      manual?: number;
    },
    random: () => number,
  ) {
    const { book, reading, reduced, tired, canRub, manual } = options;
    if (manual !== undefined && manual !== this.rubStart && this.release === undefined) {
      this.rubStart = manual;
    }
    if (!tired || !canRub || this.busy) this.nextRub = undefined;
    else {
      this.nextRub ??= Math.max(this.cooldown, now + 2.4 + random() * 2.8);
      if (now >= this.nextRub) {
        this.rubStart = this.nextRub;
        this.nextRub = undefined;
      }
    }
    if (this.rubStart !== undefined) {
      const elapsed = now - this.rubStart;
      if (!canRub || (!tired && manual === undefined)) this.release ??= now;
      if (this.release === undefined) {
        this.lastRubTime = elapsed;
        this.strength = 1;
      } else {
        this.strength = 1 - ease((now - this.release) / 0.58);
      }
      if (elapsed >= rubDuration || !this.strength || reduced) {
        this.cooldown = now + 48 + random() * 38;
        this.rubStart = this.release = undefined;
        this.strength = 0;
      }
    }
    const rub = [0.18, 0].map((delay) => {
      const t = this.lastRubTime - delay;
      return ease(t / 0.93) * ease((3.36 - t) / 0.97) * this.strength;
    });
    const contact = Math.max(...rub);
    const lift = book && !contact;
    const before = this.lift;
    this.lift = reduced ? +lift : clamp(this.lift + dt * (lift ? 1 / 1.05 : -1 / 0.68));
    if (!this.lift) this.scan = 0;
    else if (lift && reading && !reduced && this.lift >= 0.9) {
      this.scan += Math.max(0, dt - Math.max(0, 0.9 - before) * 1.05);
    }
    return {
      book: ease(this.lift),
      page: reduced ? [0, -0.6] : pageTarget(this.scan),
      rub,
      rubTime: this.lastRubTime,
      eyesClosed: ease((contact - 0.52) / 0.4),
    };
  }
}
