import { paintedProp } from "./prop";

export const rim = [0, 0.061, 0.061];
export const sipAngle = 0.365;

// A soft steam plume drawn camera-facing at the top of the cup.
export function makeSteam(joint: number) {
  const { quad, finish } = paintedProp(joint);
  quad([-0.063, 0, 0], [0.063, 0, 0], [0.063, 0, 0.134], [-0.063, 0, 0.134], 0xffffff);
  return finish();
}

// A handleless porcelain cup, spun around Z. The painted side faces -Y.
export function makeCup(joint: number) {
  const { quad, finish } = paintedProp(joint);
  const gold = 0xffce83,
    cream = 0xfff6e5;
  const profile = [
    [0, -0.061, 0x28354a],
    [0.043, -0.061, 0xd5985b],
    [0.044, -0.056, 0x273b58],
    [0.054, -0.05, 0x304f70],
    [0.059, -0.041, gold],
    [0.06, -0.038, 0x43788a],
    [0.062, 0.038, 0x5d9fa1],
    [0.062, 0.044, gold],
    [0.062, 0.047, cream],
    [0.062, 0.055, gold],
    [0.062, 0.06, 0xffe6b3],
    [0.059, 0.061, cream],
    [0.056, 0.058, 0xd9bfa9],
    [0.056, -0.045, 0xb89074],
    [0, -0.045, 0],
  ];
  const tint = (rgb: number, k: number) =>
    [16, 8, 0].reduce((n, b) => n + (Math.min(255, Math.round(((rgb >> b) & 255) * k)) << b), 0);
  const n = 64;
  for (let i = 0; i < n; i++) {
    const a = (2 * Math.PI * i) / n,
      b = (2 * Math.PI * (i + 1)) / n;
    const point = (angle: number, r: number, z: number) => [
      r * Math.sin(angle),
      -r * Math.cos(angle),
      z,
    ];
    const light =
      0.76 + 0.29 * Math.cos(a + 0.48) + 0.33 * Math.pow(Math.max(0, Math.cos(a + 0.8)), 90);
    for (let k = 1; k < profile.length; k++) {
      const [r, z, color] = profile[k - 1],
        [s, h] = profile[k];
      quad(point(a, r, z), point(b, r, z), point(b, s, h), point(a, s, h), tint(color, light));
    }
    const tea = (angle: number, r: number) => point(angle, r, 0.038);
    quad(tea(a, 0), tea(b, 0), tea(b, 0.052), tea(a, 0.052), 0x9c5030, true);
    quad(
      tea(a, 0.052),
      tea(b, 0.052),
      tea(b, 0.0565),
      tea(a, 0.0565),
      i < 12 ? 0xffc15e : 0xd68132,
      true,
    );
  }
  // Wrap the cat and whiskers around the glaze.
  const mark = (x: number, z: number, layer = 0) => {
    const radius = 0.0617 + 0.026 * z + 0.00045 * layer;
    return [radius * Math.sin(x / 0.061), -radius * Math.cos(x / 0.061), z];
  };
  function oval(x: number, z: number, w: number, h: number, color: number, layer = 0) {
    // Narrow vertical strips follow the curve without sinking into the glaze.
    const edge = (i: number, s: number) => {
      const t = (i * Math.PI) / 24;
      return mark(x + w * Math.cos(t), z + s * h * Math.sin(t), layer);
    };
    for (let i = 0; i < 24; i++)
      quad(edge(i, 1), edge(i, -1), edge(i + 1, -1), edge(i + 1, 1), color);
  }
  oval(0, 0, 0.026, 0.018, cream);
  for (const s of [-1, 1]) {
    const p = mark(s * 0.023, 0.005);
    quad(p, mark(s * 0.022, 0.026), mark(s * 0.006, 0.014), p, cream);
    oval(s * 0.01, 0.002, 0.0031, 0.004, 0x243147, 1);
    oval(s * 0.01 - 0.0007, 0.0035, 0.0011, 0.0011, cream, 2);
    oval(s * 0.017, -0.004, 0.0038, 0.0018, 0xef948d, 1);
    for (const z of [-0.007, 0.001]) {
      const x = 0.034 * s;
      quad(
        mark(0.022 * s, z),
        mark(x, z * 1.5),
        mark(x, z * 1.5 + 0.0016),
        mark(0.022 * s, z + 0.0016),
        gold,
      );
    }
  }
  oval(0, -0.003, 0.0024, 0.0018, 0xba615e, 1);
  return finish();
}
