import { ease } from "./catalogue";

export const standingHabits = [
  { name: "brush_hair", duration: 5.3, release: 1.36 },
  { name: "hold_wrist", duration: 8.6, release: 0.74 },
  { name: "tiptoe_peek", duration: 5.1, release: 0.62 },
  { name: "rub_shoulder", duration: 6.4, release: 1.26 },
] as const;
export type StandingHabit = (typeof standingHabits)[number]["name"];

export function standingPose(name: StandingHabit, t: number, side: number, fade: number) {
  const pulse = (a: number, b: number, c: number, d: number) =>
    ease((t - a) / (b - a)) * ease((d - t) / (d - c));
  const brush = name === "brush_hair";
  const hold = name === "hold_wrist";
  const peek = name === "tiptoe_peek";
  const rub = name === "rub_shoulder";

  // Fingers arrive at the temple first. The lock trails the downward sweep.
  const touch = brush ? pulse(0.26, 1.87, 3.37, 5.29) : 0;
  const stroke = brush ? ease((t - 1.91) / 1.31) : 0;
  const strand = brush ? pulse(1.63, 2.77, 3.1, 4.16) - 0.16 * pulse(4.05, 4.31, 4.36, 4.86) : 0;
  const tuck = brush ? pulse(0, 1.6, 2.82, 4.92) : 0;

  // One wrist settles before the other hand covers it. Let go in reverse.
  const offer = hold ? pulse(0, 1.53, 7.17, 8.6) : 0;
  const cover = hold ? pulse(0.48, 2.08, 6.45, 8.01) : 0;
  const sway = hold ? pulse(0.49, 2.65, 3.19, 5.55) - 0.72 * pulse(4.31, 6.37, 6.59, 8.51) : 0;
  const drift = hold ? pulse(2.4, 3.41, 4.87, 6.16) : 0;

  // Look first, then rise onto both forefeet and ease the heels back down.
  const look = peek ? pulse(0, 0.64, 3.24, 4.25) : 0;
  const rise = peek ? pulse(0.62, 1.96, 2.69, 4.17) + 0.085 * pulse(1.58, 1.92, 1.97, 2.43) : 0;
  const lean = peek ? pulse(0.21, 1.49, 2.73, 5.1) : 0;

  // A small second pass travels less far before the shoulder relaxes.
  const reach = rub ? pulse(0.14, 1.86, 4.63, 6.36) : 0;
  const knead = rub ? pulse(1.88, 2.44, 2.51, 3.21) + 0.7 * pulse(3.2, 3.75, 3.85, 4.53) : 0;
  const shrug = rub ? pulse(0, 1.4, 2.31, 5.4) : 0;
  return {
    side,
    touch: touch * fade,
    stroke,
    strand: strand * fade,
    offer: offer * fade,
    cover: cover * fade,
    rise: rise * fade,
    reach: reach * fade,
    knead,
    x: side * fade * (0.53 * look - 0.44 * drift - 0.22 * tuck - 0.34 * shrug),
    y: fade * (0.65 * look - 0.32 * cover - 0.38 * shrug),
    pitch: fade * (3 * cover - 6 * lean + 4 * shrug),
    tilt: side * fade * (-8 * tuck + 4.5 * sway + 5.5 * lean + 9 * shrug),
    forward: fade * (4 * lean + 2 * cover + 2.6 * reach),
    shift: side * fade * (0.83 * sway + 0.38 * tuck + 0.48 * reach),
    shoulder: fade * (0.85 * offer + 1.7 * rise),
    shrug: -side * fade * (shrug + 0.45 * knead),
    blink:
      fade *
      (brush
        ? pulse(1.87, 2.07, 2.16, 2.43)
        : rub
          ? pulse(2.2, 2.63, 3.61, 4.17)
          : hold
            ? pulse(4.69, 4.93, 5.03, 5.31)
            : 0),
    ears: fade * (5.2 * shrug - 8 * look + 4 * tuck),
    tail: side * fade * (0.78 * sway - 0.72 * rise + 0.52 * tuck),
  };
}
