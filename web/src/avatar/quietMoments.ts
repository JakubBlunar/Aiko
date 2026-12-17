import { ease, type Seat } from "./catalogue";
import { seatedHabits, seatedPose, type SeatedHabit } from "./seatedIdles";
import { standingHabits, standingPose, type StandingHabit } from "./standingIdles";

export type IdlePreview = SeatedHabit | StandingHabit;
const habits = [
  { name: "listen_sideways", duration: 2.7 },
  { name: "slow_blink", duration: 3.4 },
  { name: "loosen_neck", duration: 4.6 },
] as const;
const seated = [...habits, ...seatedHabits] as const;
// Keep the original three moments at the same points in the deterministic
// lab sequence. In the app each of the seven choices is equally likely.
const extended = standingHabits.map((h) => ({ ...h, standing: true as const }));
const standing = [habits[0], ...extended.slice(0, 2), ...habits.slice(1), ...extended.slice(2)];

// Share one clock so posture-specific habits never compete with a neck roll or a glance.
export class QuietMoments {
  private due?: number;
  private choice = -1;
  private side = 1;
  private lastTime = 0;
  private release?: number;
  private seat: Seat = "stand";

  sample(
    now: number,
    quiet: boolean,
    random: () => number,
    seat: Seat = "stand",
    preview?: IdlePreview,
  ) {
    if (seat !== this.seat) {
      this.seat = seat;
      this.choice = -1;
      this.due = undefined;
    }
    const pool = seat === "stand" ? standing : seated;
    const count = pool.length;
    const requested = preview && quiet ? pool.findIndex((h) => h.name === preview) : -1;
    if (!quiet) {
      this.due = undefined;
      this.release ??= now;
    } else if (requested >= 0) {
      this.due = now;
    } else if (this.due === undefined) {
      this.due = now + 5 + random() * 5;
    }
    if (this.due !== undefined && now >= this.due) {
      // Draw without repeating the previous gesture.
      this.choice =
        requested >= 0
          ? requested
          : this.choice < 0
            ? Math.floor(random() * count)
            : (this.choice + 1 + Math.floor(random() * (count - 1))) % count;
      this.side = random() < 0.5 ? -1 : 1;
      this.lastTime = this.due;
      this.due = Math.max(now, this.due + pool[this.choice].duration) + 11 + random() * 14;
      this.release = undefined;
    }
    const habit = pool[this.choice];
    // On interruption, return from the current pose without finishing the reach.
    const t = (this.release ?? now) - this.lastTime;
    const fade =
      this.release === undefined
        ? 1
        : 1 - ease((now - this.release) / (habit && "release" in habit ? habit.release : 0.24));
    const active = habit && t < habit.duration && fade > 0;
    const lap =
      active && "release" in habit && !("standing" in habit)
        ? seatedPose(habit.name, t, this.side, fade)
        : undefined;
    const upright =
      active && "standing" in habit ? standingPose(habit.name, t, this.side, fade) : undefined;
    const pose = lap ?? upright;
    const name = active ? habit.name : undefined;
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
      canPreview: quiet && !active,
      upright,
      lap,
      glance: this.side * glance,
      tilt: this.side * (7 * tilt + 13 * roll),
      pitch: -4 * inhale + 6 * exhale + 8 * dip,
      shoulder: 3 * inhale - 1.5 * exhale + (pose?.shoulder ?? 0),
      shrug: this.side * roll + (upright?.shrug ?? 0),
      close: rest ? pulse(0.99, 1.36, 1.87, 2.42) : 0.74 * dip + (pose?.blink ?? 0),
      ears: [1, -1].map((s) => (this.side === s ? -22 : 5) * ear + 7 * exhale + (pose?.ears ?? 0)),
      tail: this.side * (tilt + 0.6 * roll) + (pose?.tail ?? 0),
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
