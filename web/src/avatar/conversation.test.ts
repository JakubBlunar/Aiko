import { expect, it } from "vitest";
import { neutral, type Context } from "./catalogue";
import { Director } from "./director";
import { Conversation } from "./conversation";

const mic = { ...neutral, voice: "listening" };
const hearing = { ...mic, hearing: true, inputLevel: 0.18 };
const thinking = { ...neutral, thinking: true };
const talking = { ...neutral, speaking: true, amplitude: 0.4 };
function start(ctx: Context) {
  const d = new Director(ctx, () => 0.5);
  d.sample(0, ctx);
  return d;
}

it("waits for real speech, then settles once on a pause instead of following the meter", () => {
  const open = { ...mic, inputLevel: 0.8 };
  const d = start(open);
  for (const t of [1, 3, 5]) expect(d.sample(t, open).turn.tilt).toBe(0);
  d.sample(6, hearing);
  expect(d.sample(7, hearing).turn.tilt).toBeGreaterThan(5);
  const pause = { ...hearing, inputLevel: 0 };
  d.sample(7.21, pause);
  expect(d.sample(7.53, pause).turn.pitch).toBeGreaterThan(1.5);
  d.sample(7.75, hearing);
  d.sample(8.43, hearing);
  d.sample(8.67, pause);
  expect(d.sample(8.99, pause).turn.pitch).toBeLessThan(0.1);
  expect(
    start({ ...mic, listenPosture: "lean_in" }).sample(1, { ...mic, listenPosture: "lean_in" }).turn
      .tilt,
  ).toBeGreaterThan(5);
});

it("reacts to the user's hints without faking a spoken response or replaying a grin", () => {
  const react = (hint: Parameters<Director["backchannel"]>[0]) => {
    const d = start(mic);
    d.backchannel(hint, 0);
    d.backchannel(hint, 0.3);
    const f = d.sample(0.42, mic);
    expect(f.face.Speak).toBe(0);
    expect(f.face.Grin).toBeFalsy();
    expect(d.sample(1.95, neutral).face.Grin).toBeFalsy();
    return f;
  };
  expect(react("agreement").turn.pitch).toBeGreaterThan(5);
  expect(react("surprise").turn.lift).toBeGreaterThan(0.85);
  expect(react("amusement").turn.smile).toBeGreaterThan(0.8);
  expect(react("concern").turn.brow).toBeLessThan(-0.9);
  expect(react("disagreement").turn.lean).toBeLessThan(-1);
  expect(react("confused").turn.tilt).toBeGreaterThan(6);
  expect(react("thinking").turn.ponder).toBe(0);
});

it("looks away first, touches the chin only once, and lets speech own the jaw", () => {
  const d = start(thinking);
  const glance = d.sample(0.71, thinking);
  expect(glance.eyes[0]).toBeGreaterThan(0.4);
  expect(glance.eyes[1]).toBeGreaterThan(0.3);
  expect(glance.turn.ponder).toBe(0);
  expect(d.sample(2.26, thinking).turn.ponder).toBe(1);
  expect(d.sample(2.88, thinking).turn.tap).toBe(1);
  for (const t of [5.1, 7, 9.5, 15, 17]) expect(d.sample(t, thinking).turn.ponder).toBe(0);
  const c = start(thinking);
  c.sample(2.3, thinking);
  const answer = { ...talking, thinking: true, voice: "thinking" };
  const first = c.sample(2.31, answer);
  expect(first.face.Speak).toBeGreaterThan(0);
  expect(first.face.Speak).toBeLessThan(0.54);
  expect(c.sample(2.6, answer).face.Speak).toBeCloseTo(0.54);
  expect(first.turn.ponder).toBe(1);
  expect(first.gesture).toBeUndefined();
  expect(c.sample(2.71, answer).turn.ponder).toBeCloseTo(0.5);
  expect(c.sample(3.21, answer).turn.ponder).toBe(0);
  expect(c.sample(3.5, answer).gesture).toBeDefined();
});

it("yields to incoming speech and spaces out hand movements between turns", () => {
  const d = start(thinking);
  expect(d.sample(2.4, thinking).turn.ponder).toBe(1);
  const interruption = { ...hearing, thinking: true };
  d.sample(2.5, interruption);
  expect(d.sample(3.55, interruption).turn.ponder).toBe(0);
  expect(d.sample(3.56, interruption).turn.tilt).toBeGreaterThan(5);
  d.sample(4, thinking);
  expect(d.sample(6.4, thinking).turn.ponder).toBe(0);
  d.sample(23, mic);
  d.sample(24, thinking);
  expect(d.sample(26.4, thinking).turn.ponder).toBe(1);
});

it("respects occupied hands, stillness and explicit movements", () => {
  const overrides: Partial<Context>[] = [
    { reduced: true },
    { sleep: "asleep" },
    { energy: 0 },
    { listenPosture: "give_space" },
    { listenPosture: "hold_still" },
    { activity: "reading" },
    { accessories: { crossed_arms: true } },
    { accessories: { lollipop: true } },
  ];
  for (const override of overrides) {
    const ctx = { ...thinking, ...override };
    const d = start(ctx);
    expect(d.sample(2.4, ctx).turn.ponder).toBe(0);
    d.sample(3, { ...hearing, ...override });
    expect(d.sample(4, { ...hearing, ...override }).turn.tilt).toBe(0);
  }
  const d = start(thinking);
  d.cue({ name: "peace_sign" }, 0);
  expect(d.sample(2.3, thinking).turn.ponder).toBe(0);
  d.suspend();
  expect(d.sample(12, thinking).turn.ponder).toBe(0);
});

it("handles an arbitrary clock origin, alternating glances and a quick interruption", () => {
  const c = new Conversation();
  const think = (t: number) => c.sample(1000 + t, thinking, "think", () => 0.5);
  expect(think(0).ponder).toBe(0);
  expect(think(0.8).x).toBeGreaterThan(0);
  expect(think(2.7).ponder).toBe(1);
  think(6.5);
  expect(think(7.3).x).toBeLessThan(0);
  const quick = start(thinking);
  quick.sample(0.55, thinking);
  expect(quick.sample(0.6, talking).turn.ponder).toBe(0);
});
