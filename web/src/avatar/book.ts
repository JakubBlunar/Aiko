// An open, cloth-bound pocket book. Local +Y faces the reader and +Z is
// the top of the page. Both wrist targets and the cover use this frame.
export const coverWidth = 0.14;
export const coverRise = 0.056;

type Point = number[];
export function makeBook(joint: number) {
  const vertices: number[] = [],
    indices: number[] = [];
  function quad(a: Point, b: Point, c: Point, d: Point, color: number) {
    const start = vertices.length / 17;
    const r = (color >> 16) / 255,
      g = ((color >> 8) & 255) / 255,
      blue = (color & 255) / 255;
    for (const [x, y, z] of [a, b, c, d])
      vertices.push(x, y, z, 0, -1, 0, r, g, joint, 0, 0, 0, 1, 0, 0, 0, blue);
    indices.push(start, start + 1, start + 2, start, start + 2, start + 3);
  }
  const leather = 0x294365,
    edge = 0x16243e,
    gold = 0xe9ba78,
    light = 0xffe6ad;
  for (const s of [-1, 1]) {
    const point = (x: number, z: number, depth = 0) => [
      s * (0.009 + x),
      (x * coverRise) / coverWidth + depth,
      z,
    ];
    const rect = (l: number, r: number, b: number, t: number, y: number, color: number) =>
      quad(point(l, b, y), point(r, b, y), point(r, t, y), point(l, t, y), color);
    const top = 0.105,
      w = coverWidth;
    rect(0, w, -top, top, 0, s === 1 ? leather : 0x233956);
    rect(0, w, -top, top, 0.005, edge);
    quad(point(w, -top), point(w, top), point(w, top, 0.005), point(w, -top, 0.005), edge);
    for (const z of [-top, top])
      quad(point(0, z), point(w, z), point(w, z, 0.005), point(0, z, 0.005), 0x466386);

    // Gilt frame, raised corner tabs, a crescent in a field of stars.
    for (const x of [0.008, w - 0.01]) rect(x, x + 0.0017, -0.097, 0.097, -0.0006, gold);
    for (const z of [-0.097, 0.095]) rect(0.008, w - 0.008, z, z + 0.002, -0.0006, gold);
    const star = (x: number, z: number, r: number) => {
      for (const i of [-1, 1])
        for (const j of [-1, 1])
          quad(
            point(x, z, -0.0012),
            point(x + 0.76 * i * r, z, -0.0012),
            point(x + 0.2 * i * r, z + 0.2 * j * r, -0.0012),
            point(x, z + j * r, -0.0012),
            light,
          );
    };
    for (const x of [0.018, w - 0.018]) for (const z of [-0.086, 0.086]) star(x, z, 0.007);
    for (const [x, z, r] of [
      [0.039, 0.028, 0.004],
      [0.1, 0.046, 0.006],
      [0.07, -0.04, 0.005],
      [0.104, -0.021, 0.003],
      [0.078, 0.015, 0.008],
    ])
      star(x, z, r);
    for (let i = 0; i < 32; i++) {
      const moon = (t: number, inner: boolean) => {
        const a = t * 3.97 + 1.22;
        const x = inner ? 0.012 + 0.029 * Math.cos(a + 0.27 * (2 * t - 1)) : 0.031 * Math.cos(a);
        return point(0.067 + x, 0.009 + 0.031 * Math.sin(a), -0.001);
      };
      quad(
        moon(i / 32, false),
        moon((i + 1) / 32, false),
        moon((i + 1) / 32, true),
        moon(i / 32, true),
        gold,
      );
    }
    for (const z of [-0.065, -0.059]) rect(0.046, 0.094, z, z + 0.0017, -0.0007, gold);

    // Rounded page blocks with visible leaf edges and a shallow gutter.
    const paper = (x: number, z: number, k = 1) =>
      point(x, z, 0.005 + k * (0.013 + 0.011 * Math.sin((Math.PI * x) / 0.136)));
    const leaf = (x: number, z: number) => paper(x, z);
    for (let i = 0; i < 24; i++) {
      const l = (0.136 * i) / 24,
        r = (0.136 * (i + 1)) / 24;
      quad(
        leaf(l, -0.101),
        leaf(r, -0.101),
        leaf(r, 0.101),
        leaf(l, 0.101),
        i < 2 ? 0xe1c7a6 : 0xfff1d6,
      );
      for (const z of [-0.101, 0.101])
        for (let n = 0; n < 5; n++) {
          const a = n / 5,
            b = (n + 1) / 5;
          quad(
            paper(l, z, a),
            paper(r, z, a),
            paper(r, z, b),
            paper(l, z, b),
            n % 2 ? 0xe6ca9d : 0xffefcd,
          );
        }
    }
    quad(
      paper(0.136, -0.101, 0),
      paper(0.136, 0.101, 0),
      leaf(0.136, 0.101),
      leaf(0.136, -0.101),
      0xe6ca9d,
    );
    for (let row = 0; row < 16; row++) {
      const z = 0.078 - row * 0.0105;
      for (let word = 0; word < 5; word++) {
        const x = 0.017 + 0.021 * word,
          r = x + 0.013 + 0.005 * Math.cos(row * 37 + word * 9);
        if (row % 5 === 4 && word > 2) break;
        const ink = (x: number, z: number) => paper(x, z, 1.05);
        quad(ink(x, z), ink(r, z), ink(r, z + 0.0017), ink(x, z + 0.0017), 0x927966);
      }
    }
  }
  const band = (l: number, r: number, b: number, t: number, y: number, c: number) =>
    quad([l, y, b], [r, y, b], [r, y, t], [l, y, t], c);
  band(-0.009, 0.009, -0.105, 0.105, 0, edge);
  band(-0.007, 0.007, -0.105, 0.105, -0.001, 0x40567c);
  for (const z of [-0.095, -0.086, 0.082, 0.091]) band(-0.009, 0.009, z, z + 0.004, -0.002, gold);
  band(-0.009, 0.009, -0.101, 0.101, 0.018, 0xc0a37c);
  for (const z of [-0.101, 0.101])
    quad([-0.009, 0, z], [0.009, 0, z], [0.009, 0.018, z], [-0.009, 0.018, z], 0xf1d8ae);
  quad(
    [-0.006, 0.015, -0.096],
    [0.006, 0.015, -0.096],
    [0.016, -0.025, -0.143],
    [0.004, -0.025, -0.15],
    0xc04950,
  );
  return { vertices: new Float32Array(vertices), indices: new Uint16Array(indices) };
}
