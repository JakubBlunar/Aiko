import { approach, clamp, ease, type Context } from "./catalogue";

type Gesture = "offer" | "weigh" | "heart" | "open" | "soothe" | "beat";

// The queue supplies one spoken chunk at a time, sometimes only a reaction.
// Prefer an explicit speech act to the general mood of the delivery.
function choose(line: string, reaction: string): Gesture {
  if (/\b(either\b.{1,120}\bor|on the other hand|two options|versus)\b/iu.test(line))
    return "weigh";
  if (/[?？]/u.test(line)) return "offer";
  if (/\b(thank(s| you)|i appreciate|i['’]m sorry|i love you)\b|ďakujem|děkuji/iu.test(line))
    return "heart";
  if (/\b(it['’]s (okay|alright)|take your time|no rush|don['’]t worry|i['’]m here)\b/iu.test(line))
    return "soothe";
  if (
    ["excited", "enthusiastic", "surprised"].includes(reaction) ||
    (line.includes("!") && ["cheerful", "proud", "amused"].includes(reaction))
  )
    return "open";
  if (["curious", "confused"].includes(reaction)) return "offer";
  if (["tender", "embarrassed", "wistful"].includes(reaction)) return "heart";
  if (["gentle", "concerned", "sad"].includes(reaction)) return "soothe";
  return "beat";
}

interface Stroke {
  kind: Gesture;
  side: number;
  start: number;
  duration: number;
  strength: number;
  release?: { start: number; duration: number };
}

export class SpeechGestures {
  private stroke?: Stroke;
  private next = 0;
  private voiced = -Infinity;
  private side = 1;
  private line?: string;
  private level = 0;

  sample(now: number, dt: number, ctx: Context, reaction: string, drive: number, free: boolean) {
    const speech = ctx.speaking && reaction !== "silence" && reaction !== "earcon";
    const sound = speech && ctx.amplitude > 0.015;
    if (sound) this.voiced = now;
    this.level = approach(this.level, sound ? clamp(ctx.amplitude * 1.65) : 0, dt, 0.11);
    const line = ctx.speechText ?? "";
    const enabled = free && !ctx.reduced && drive > 0;
    if (!speech || now - this.voiced > 0.55) this.line = undefined;

    // Leave quiet space between strokes. A new sentence may take the next
    // opening sooner, but never changes the intent of a hand in mid-air.
    const fresh = this.line !== line;
    // On sustained speech wait for a rise in volume or a strong syllable.
    const emphasis = ctx.amplitude > 0.32 || ctx.amplitude * 1.65 > this.level + 0.06;
    if (
      !this.stroke &&
      enabled &&
      sound &&
      (fresh || emphasis) &&
      now >= this.next - (fresh ? 0.8 : 0)
    ) {
      const kind = fresh ? choose(line, reaction) : "beat";
      const soft = ["sad", "gentle", "tender", "tired", "nervous", "concerned"].includes(reaction);
      const strength = clamp(drive * (soft ? 0.55 : 0.75 + ctx.arousal * 0.45));
      this.line = line;
      this.side *= -1;
      this.stroke = {
        kind,
        side: this.side,
        start: now,
        strength,
        duration: (kind === "beat" ? 1.65 : kind === "weigh" ? 2.55 : 1.97) + (1 - strength) * 0.48,
      };
    }
    const pose = this.stroke;
    if (!pose) return;
    if (ctx.reduced) {
      this.stroke = undefined;
      return;
    }
    if (!enabled || !speech || now - this.voiced > 0.24)
      pose.release ??= { start: now, duration: enabled ? 0.62 : 0.43 };

    const { kind, strength, side, start, duration } = pose;
    const age = now - start;
    const release =
      pose.release === undefined ? 1 : 1 - ease((now - pose.release.start) / pose.release.duration);
    const t = age / duration;
    if (release === 0 || t >= 1) {
      this.stroke = undefined;
      this.next = now + 1.05 + (1 - strength) * 0.95;
      return;
    }
    const lift = [1, -1].map((s) => {
      const lead = side === s;
      if (kind === "weigh") {
        // Present one option first, then transfer emphasis to the other.
        const u = lead ? t : t - 0.26;
        return ease(u / 0.27) * Math.min(ease((0.74 - u) / 0.28), release);
      }
      if (!lead && kind !== "open") return 0;
      const phase = lead ? t : (t - 0.065) / 0.935;
      return ease(phase / 0.34) * Math.min(ease((1 - phase) / 0.36), release);
    });
    // The wrist leads the softer follow-through, with a second smaller beat.
    const accent = 0.5 * this.level + 0.5 * Math.sin((t - 0.23) * Math.PI * 4);
    return { kind, lift, strength, accent, side };
  }
}
