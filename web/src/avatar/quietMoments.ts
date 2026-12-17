import { ease } from "./catalogue";

const habits = ["listen_sideways", "slow_blink", "loosen_neck"] as const;
const lengths = [2.7, 3.4, 4.6];

// Quiet moments don't own any limbs. They can share a standing hip rest,
// but must yield to the conversation and never queue behind it.
export class QuietMoments {
  private due?: number;
  private choice = -1;
  private side = 1;
  private lastTime = 0;
  private release?: number;

  sample(now: number, quiet: boolean, random: () => number) {
    if (!quiet) {
      this.due = undefined;
      this.release ??= now;
    } else if (this.due === undefined) {
      this.due = now + 5 + random() * 5;
    }
    if (this.due !== undefined && now >= this.due) {
      // Draw without repeating the previous gesture.
      this.choice =
        this.choice < 0
          ? Math.floor(random() * habits.length)
          : (this.choice + 1 + Math.floor(random() * (habits.length - 1))) % habits.length;
      this.side = random() < 0.5 ? -1 : 1;
      this.lastTime = this.due;
      this.due = Math.max(now, this.due + lengths[this.choice]) + 11 + random() * 14;
      this.release = undefined;
    }
    const t = now - this.lastTime;
    const fade = this.release === undefined ? 1 : 1 - ease((now - this.release) / 0.24);
    const name =
      this.choice >= 0 && t < lengths[this.choice] && fade ? habits[this.choice] : undefined;
    const pulse = (a: number, b: number, c: number, d: number) =>
      fade * ease((t - a) / (b - a)) * ease((d - t) / (d - c));
    const curious = name === "listen_sideways";
    const rest = name === "slow_blink";
    const loosen = name === "loosen_neck";
    const ear = curious ? pulse(0, 0.16, 0.21, 0.53) + 0.58 * pulse(0.36, 0.51, 0.62, 1.12) : 0;
    const glance = curious ? pulse(0.14, 0.31, 1.57, 1.97) : 0;
    const tilt = curious ? pulse(0.34, 1.02, 1.64, 2.64) : 0;
    const inhale = rest ? pulse(0, 1.15, 1.37, 3.22) : 0;
    const exhale = rest ? pulse(1.34, 2.18, 2.4, 3.4) : 0;
    const roll = loosen ? pulse(0.06, 1.13, 1.66, 3.13) - 0.55 * pulse(2.4, 3.24, 3.48, 4.58) : 0;
    const dip = loosen ? pulse(1.51, 2.44, 2.58, 3.6) : 0;
    return {
      name,
      glance: this.side * glance,
      tilt: this.side * (7 * tilt + 13 * roll),
      pitch: -4 * inhale + 6 * exhale + 8 * dip,
      shoulder: 3 * inhale - 1.5 * exhale,
      shrug: this.side * roll,
      close: rest ? pulse(0.99, 1.36, 1.87, 2.42) : 0.74 * dip,
      ears: [1, -1].map((s) => (this.side === s ? -22 : 5) * ear + 7 * exhale),
      tail: this.side * (tilt + 0.6 * roll),
    };
  }
}

export const stretchDuration = 5.6;

export function stretchPose(t: number) {
  // Lead with one paw on the way up, then let the other drop first.
  const lift = [0, 0.15].map(
    (lag) => ease((t - lag) / 1.64) * ease((stretchDuration - lag - t) / 1.53),
  );
  const sway =
    ease((t - 1.32) / 0.95) - 1.7 * ease((t - 2.49) / 1.04) + 0.7 * ease((t - 3.68) / 0.92);
  return { lift, sway, close: ease((t - 0.91) / 0.67) * ease((4.16 - t) / 0.89) };
}
