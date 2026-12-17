import { ease } from "./catalogue";

export const seatedHabits = [
  { name: "check_nails", duration: 5.6, release: 0.86 },
  { name: "lap_rhythm", duration: 4.8, release: 0.34 },
  { name: "cheek_rest", duration: 7.8, release: 1.05 },
  { name: "settle_in", duration: 5.9, release: 0.62 },
] as const;

export type SeatedHabit = (typeof seatedHabits)[number]["name"];

// Time in seconds. Stagger attention, weight and contact instead of moving
// the entire pose on the same curve. The mixer resolves each seat's supports.
export function seatedPose(name: SeatedHabit, t: number, side: number, fade: number) {
  const pulse = (a: number, b: number, c: number, d: number) =>
    fade * ease((t - a) / (b - a)) * ease((d - t) / (d - c));
  const nails = name === "check_nails";
  const rhythm = name === "lap_rhythm";
  const cheek = name === "cheek_rest";
  const settle = name === "settle_in";

  // Her eyes find the fingers on the way up. Turn the wrist to catch the
  // light, then glance back up a moment before lowering the hand.
  const inspect = nails ? pulse(0.08, 1.47, 4.02, 5.5) : 0;
  const watch = nails ? pulse(0.31, 0.92, 3.76, 4.68) : 0;
  const rotate = nails ? pulse(1.63, 2.37, 2.65, 3.61) : 0;

  // A pair of uneven beats, a pause and a softer answer. Each finger
  // lifts off its resting pose and returns to it in sequence.
  const beat = (delay: number) =>
    pulse(delay, delay + 0.18, delay + 0.23, delay + 0.42) +
    0.76 * pulse(delay + 0.56, delay + 0.73, delay + 0.78, delay + 0.96) +
    0.84 * pulse(delay + 2.17, delay + 2.39, delay + 2.48, delay + 2.73);
  const taps = rhythm ? [beat(0.82), beat(0.68), beat(0.55), beat(0.46)] : undefined;
  const bounce = rhythm ? beat(0.61) : 0;
  const listen = rhythm ? pulse(0, 0.85, 3.24, 4.8) : 0;

  // Bring the knuckles up before leaning on them, lift the head first to release.
  const prop = cheek ? pulse(0, 1.65, 6.18, 7.8) : 0;
  const lean = cheek ? pulse(1.06, 2.28, 5.6, 6.63) : 0;
  const away = cheek ? pulse(1.69, 2.39, 4.63, 5.26) : 0;
  const eyes = cheek ? pulse(3.43, 3.63, 3.87, 4.22) : 0;

  // Press down on both thighs, lengthen the back, then let the shoulders drop.
  const press = settle ? pulse(0, 0.98, 1.17, 2.76) : 0;
  const open = settle ? pulse(1.11, 2.75, 3.31, 5.9) : 0;
  const extend = settle ? pulse(0.64, 2.17, 2.86, 4.92) : 0;

  return {
    side,
    inspect,
    rotate,
    prop,
    taps,
    bounce,
    extend,
    support: nails
      ? pulse(0, 0.62, 4.95, 5.6)
      : cheek
        ? pulse(0, 0.8, 7, 7.8)
        : settle
          ? pulse(0, 0.61, 5.11, 5.9)
          : listen,
    x: side * (0.32 * watch - 0.13 * rotate - 0.52 * away + 0.2 * listen),
    y: -0.75 * watch + 0.32 * away - 0.37 * press + 0.24 * open,
    pitch: 7 * watch + 3 * lean + 2.6 * bounce + 4 * press - 5 * open,
    tilt: side * (5 * rotate + 11 * lean + 4 * listen - 3 * open),
    forward: 3 * inspect + 5.5 * prop + 3.5 * lean + 7 * press - 3.6 * open,
    shift: side * (4.6 * lean + 2.1 * listen - 2.4 * press),
    shoulder: 1.5 * press + 3.4 * open - 2 * lean,
    blink: eyes + (settle ? pulse(1.9, 2.35, 3.12, 3.69) : 0),
    ears: 5 * lean + 6 * open - 4 * rotate - 6 * bounce,
    tail: side * (0.56 * lean + 0.74 * bounce + 0.63 * extend),
  };
}
