import { ease } from "./catalogue";

export type Gesture = "sip_tea" | "giggle";
const duration = { sip_tea: 7.6, giggle: 2.85 };

// Respond once per event. No speech, audio or changes to the world's inventory.
export class Interactions {
  private gesture?: { name: Gesture; start: number; automatic: boolean };
  private release?: number;
  private hadTea = false;
  private amusedAt?: number;
  private laughAfter = 0;
  private listening = false;
  private perkAt = -Infinity;
  private perkAfter = 0;

  get busy() {
    return !!this.gesture;
  }

  start(name: Gesture, now: number, automatic = false) {
    this.gesture = { name, start: now, automatic };
    this.release = undefined;
    if (name === "giggle") this.laughAfter = now + 18;
    else this.hadTea = true;
  }

  suspend() {
    this.gesture = undefined;
    this.perkAt = -Infinity;
    // Do not play a stale reaction when the display becomes visible again.
    this.amusedAt = -Infinity;
  }

  sample(
    now: number,
    options: {
      tea: boolean;
      amused: boolean;
      listening: boolean;
      canPerk: boolean;
      free: boolean;
      reduced: boolean;
    },
  ) {
    const { tea, amused, listening, canPerk, free, reduced } = options;
    if (listening && !this.listening && canPerk && now >= this.perkAfter) {
      this.perkAt = now;
      this.perkAfter = now + 5;
    }
    this.listening = listening;
    if (!canPerk || reduced) this.perkAt = -Infinity;
    const age = now - this.perkAt;
    const perk = [0, 0.09].map(
      (delay) => ease((age - delay) / 0.18) * ease((0.88 + delay - age) / 0.56),
    );

    if (!tea) this.hadTea = false;
    if (!amused) this.amusedAt = undefined;
    else this.amusedAt ??= now;

    if (!this.busy && free && !reduced) {
      if (tea && !this.hadTea) this.start("sip_tea", now, true);
      // A reaction often arrives just before speech. Don't chase a stale
      // punchline once another action or the spoken response has ended.
      else if (
        !tea &&
        this.amusedAt !== undefined &&
        now >= this.laughAfter &&
        now - this.amusedAt >= 0.62 &&
        now - this.amusedAt < 1.4
      )
        this.start("giggle", now, true);
    }
    const current = this.gesture;
    if (current && (!free || (current.automatic && (current.name === "sip_tea" ? !tea : !amused))))
      this.release ??= now;
    const t = current ? (this.release ?? now) - current.start : 0;
    const out = this.release === undefined ? 0 : now - this.release;
    if (current && (reduced || t >= duration[current.name] || out >= 0.94))
      this.gesture = undefined;
    const name = this.gesture?.name;
    const pulse = (a: number, b: number, c: number, d: number) =>
      ease((t - a) / (b - a)) * ease((d - t) / (d - c));
    const cup = name === "sip_tea" ? pulse(0, 1.49, 6.16, 7.6) * ease((0.94 - out) / 0.62) : 0;
    const sip = cup ? pulse(2.07, 3.37, 4.52, 5.64) * ease((0.45 - out) / 0.45) : 0;
    const tip = cup ? pulse(3.35, 3.96, 4.14, 4.54) * ease((0.35 - out) / 0.35) : 0;
    const giggle = name === "giggle" ? pulse(0, 0.84, 1.88, 2.85) * ease((0.6 - out) / 0.6) : 0;
    const laugh =
      giggle *
      (pulse(0.51, 0.77, 0.82, 1.06) +
        0.81 * pulse(1, 1.19, 1.28, 1.49) +
        0.39 * pulse(1.48, 1.64, 1.68, 1.94));
    const close = Math.max(
      sip * pulse(2.76, 3.33, 4.18, 4.7),
      giggle * pulse(0.53, 0.8, 1.24, 1.87),
    );
    return { name, cup, sip, tip, giggle, laugh, close, perk };
  }
}
