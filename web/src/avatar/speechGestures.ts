import { approach, clamp, ease, type Context } from "./catalogue";

type Gesture = "offer" | "weigh" | "heart" | "open" | "soothe" | "beat" | "unfold";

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
  reach: number;
  release?: { start: number; duration: number };
}

export class SpeechGestures {
  private stroke?: Stroke;
  private next = 0;
  private nextBeat = 0;
  private voiced = -Infinity;
  private lead = -1;
  private line?: string;
  private intent?: Gesture;
  private level = 0;
  private readyForRise = true;

  sample(
    now: number,
    dt: number,
    ctx: Context,
    reaction: string,
    drive: number,
    free: boolean,
    random = Math.random,
  ) {
    const speech = ctx.speaking && reaction !== "silence" && reaction !== "earcon";
    const sound = speech && ctx.amplitude > 0.015;
    if (sound) this.voiced = now;
    this.level = approach(this.level, sound ? clamp(ctx.amplitude * 1.65) : 0, dt, 0.11);
    const enabled = free && !ctx.reduced && drive > 0;
    // A chunk boundary isn't a change of thought. Keep the same hand
    // through short pauses, even when the queue briefly reports idle.
    if (now - this.voiced > 1.1) this.line = undefined;

    // Consume rises even during a stroke. Sustaining a vowel or reaching
    // the end of a cooldown should never itself cause an arm lift.
    if (!sound || ctx.amplitude < 0.16) this.readyForRise = true;
    const rise = this.readyForRise && sound && ctx.amplitude >= 0.34;
    if (rise) this.readyForRise = false;

    if (!this.stroke && enabled && sound && now >= this.next) {
      const line = ctx.speechText ?? "";
      let kind: Gesture | undefined;
      let reach = 1;
      const first = this.line === undefined;
      if (line !== this.line) {
        this.line = line;
        const intent = choose(line, reaction);
        // Give a meaningful change (e.g. explanation to question) priority
        // over another small beat, without acting out every TTS fragment.
        const changed = intent !== "beat" && intent !== this.intent;
        this.intent = intent;
        if (first) this.lead = random() < 0.28 ? 1 : -1;
        if (first || changed) kind = intent;
      }
      if (!kind && rise && now >= this.nextBeat) {
        // Stronger stresses are more likely to turn the palm out.
        kind = random() + ctx.amplitude > 1.05 ? "unfold" : "beat";
        reach = (kind === "unfold" ? 0.78 : 0.6) + 0.18 * random();
      }
      if (kind) {
        const soft = ["sad", "gentle", "tender", "tired", "nervous", "concerned"].includes(
          reaction,
        );
        const strength = clamp(drive * (soft ? 0.55 : 0.75 + ctx.arousal * 0.45));
        const duration = kind === "beat" ? 1.56 + random() * 0.36 : kind === "weigh" ? 2.55 : 1.97;
        this.stroke = {
          kind,
          side: kind === "weigh" ? -1 : this.lead,
          start: now,
          strength,
          reach,
          duration: duration + (1 - strength) * 0.48,
        };
        this.nextBeat =
          now +
          (kind === "beat" || kind === "unfold" ? 4.1 : 3.2) +
          random() * 1.7 +
          (1 - strength);
      }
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
      this.next = now + 0.36 + (1 - strength) * 0.45;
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
      return pose.reach * ease(phase / 0.34) * Math.min(ease((1 - phase) / 0.36), release);
    });
    // A single wrist turn with the metered stress riding on it.
    const turn = ease((t - 0.18) / 0.24) * ease((0.82 - t) / 0.36);
    const accent = 0.52 * this.level + 0.7 * turn - 0.24;
    return { kind, lift, strength, accent, side };
  }
}
