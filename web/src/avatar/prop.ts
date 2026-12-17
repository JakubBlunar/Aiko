type Point = number[];
export function paintedProp(joint: number) {
  const vertices: number[] = [],
    indices: number[] = [];
  function quad(a: Point, b: Point, c: Point, d: Point, color: number, liquid = false) {
    const start = vertices.length / 17;
    const r = (color >> 16) / 255,
      g = ((color >> 8) & 255) / 255,
      blue = (color & 255) / 255;
    for (const [x, y, z] of [a, b, c, d])
      vertices.push(x, y, z, +liquid, -1, 0, r, g, joint, 0, 0, 0, 1, 0, 0, 0, blue);
    indices.push(start, start + 1, start + 2, start, start + 2, start + 3);
  }
  return {
    quad,
    finish: () => ({ vertices: new Float32Array(vertices), indices: new Uint16Array(indices) }),
  };
}
