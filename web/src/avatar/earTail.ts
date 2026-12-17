import { approach, clamp, ease, type Context } from "./catalogue";

type Pulse = { name: string; start: number; end: number };
type State = {
  reaction: string;
  tired: boolean;
  reading: boolean;
  listening: boolean;
  thinking: boolean;
  speaking: boolean;
  standing: number;
  power: number;
  awake: number;
  expression: number;
  gaze: number;
  perk: number[];
  ears: number[];
  wag?: Pulse;
  wiggle?: Pulse;
  tailCurl: boolean;
  idleSwing: number;
};

const bright = new Set([
  "excited",
  "enthusiastic",
  "cheerful",
  "playful",
  "amused",
  "proud",
  "cheer_on",
  "beam",
  "peace_sign",
  "playful_wink",
  "mischievous",
  "giggle",
]);
const alertEmotions = new Set(["curious", "surprised", "confused", "all_ears", "aha", "awestruck"]);
const tense = new Set([
  "angry",
  "frustrated",
  "nervous",
  "defiant",
  "skeptical",
  "pout",
  "sulky",
  "pouty",
]);
const soft = new Set([
  "warm",
  "tender",
  "gentle",
  "calm",
  "grateful",
  "relieved",
  "bashful",
  "friendly",
  "embarrassed",
]);
const low = new Set(["sad", "melancholy", "concerned", "wistful", "sympathy", "tired", "cry"]);

function envelope(cue: Pulse | undefined, now: number) {
  return cue ? ease((now - cue.start) / 0.13) * ease((cue.end - now) / 0.23) : 0;
}

// Angles here are small additions to the authored idle and seat poses.
// Keep one clock through changes of emotion, speed and explicit gestures.
export class EarTailMotion {
  private phase = 0;
  private speed = 1.5;
  private sweep = 0;
  private carry = 0;
  private tension = 0;
  private curl = 0;
  private level = 1;
  private restAngle = 0;
  private forward = 0;
  private tips = [0, 0];
  private wiggle = 0;
  private flick = Array<number>(6).fill(0);
  private swivel = 0;
  private twitchAt = -Infinity;
  private nextTwitch = 0;
  private lead = 1;

  sample(now: number, dt: number, ctx: Context, state: State) {
    const { reaction, reading, listening, thinking, speaking, standing, tired, awake } = state;
    const arousal = clamp(ctx.arousal);
    const valence = clamp(ctx.valence, -1, 1);
    const emotion = reaction === "neutral" ? ctx.mood : reaction;
    const joy = bright.has(emotion);
    const interest = alertEmotions.has(emotion);
    const warm = soft.has(emotion);
    const subdued = tired || low.has(emotion);
    const tenseMood = tense.has(emotion) || (valence < -0.42 && arousal > 0.62);
    const still = ctx.reduced || ctx.listenPosture === "hold_still";
    const quiet = ctx.listenPosture === "give_space";
    const energy = clamp(state.power, 0, 1.2) * (ctx.lowEnergy ? 0.6 : 1);
    const focus = reading || thinking || reaction === "sip_tea";
    const activity = quiet
      ? 0.22
      : subdued
        ? 0.35
        : focus
          ? 0.43
          : listening
            ? 0.66
            : speaking
              ? 1.08
              : 1;
    const vitality = activity * energy;
    const wag = envelope(state.wag, now);
    this.wiggle = approach(this.wiggle, envelope(state.wiggle, now), dt, 0.06);
    const explicit = state.wag?.name;
    const wagWeight = explicit === "tail_flick" ? 0 : wag;
    const rate = explicit === "tail_wag_fast" ? 9 : explicit === "tail_wag_slow" ? 2.8 : 5.6;
    const tempo =
      (0.78 + 2.24 * arousal + (joy ? 0.98 : warm ? -0.27 : 0)) *
      (0.34 + 0.66 * activity) *
      (ctx.lowEnergy ? 0.74 : 1);
    const speed = tempo + (rate - tempo) * wagWeight;
    // Integrate the smoothed speed, so a change halfway through a sweep
    // can't teleport the tip or restart the wave at the base.
    const previous = this.speed;
    this.speed = approach(previous, speed, dt, 0.18);
    this.phase = (this.phase + speed * dt + (previous - this.speed) * 0.18) % (16 * Math.PI);
    // Vary the length and timing of successive sweeps. Both secondary
    // waves complete whole cycles at the eight-revolution wrap point.
    const stride = 0.85 + 0.15 * Math.cos(this.phase * 0.375);
    const wave = this.phase + 0.32 * Math.sin(this.phase * 0.625);
    const amplitude =
      (1.45 + 2.35 * arousal + 0.6 * valence + (joy ? 1.8 : 0)) * (tenseMood ? 0.46 : 1) * vitality;
    this.sweep = approach(this.sweep, amplitude + (7.4 - amplitude) * wagWeight, dt, 0.24);
    const raised = subdued ? -0.46 : joy ? 1 : interest ? 0.63 : warm ? 0.35 : 0;
    this.carry = approach(this.carry, (raised + 0.35 * valence) * vitality, dt, 0.46);
    this.tension = approach(
      this.tension,
      tenseMood ? vitality * (0.4 + arousal * 0.6) : 0,
      dt,
      0.28,
    );
    this.curl = approach(this.curl, state.tailCurl ? 1 : 0, dt, 0.24);
    this.level = approach(this.level, still ? 0 : awake, dt, 0.28);
    const level = ctx.reduced ? 0 : this.level;
    const tail = this.flick.map((last, i) => {
      const u = i / 5;
      const phase = wave - i * 0.53;
      const pulseTime = explicit === "tail_flick" ? now - state.wag!.start - i * 0.046 : -1;
      const flick =
        pulseTime < 0
          ? 0
          : wag * Math.sin(13 * pulseTime) * Math.exp(-3.7 * pulseTime) * (5 + 24 * u);
      this.flick[i] = approach(last, flick, dt, 0.047);
      // A tense tail holds close and twitches at the end. A happy arc
      // starts at the hips and travels to a loose, lifted tip.
      const twitch = Math.sin(phase * 3) * Math.pow((1 + Math.cos(phase)) / 2, 4);
      const swing =
        this.sweep * stride * (0.84 * Math.sin(phase) + 0.16 * Math.sin(phase * 2)) +
        this.tension * 17 * u * u * twitch +
        this.flick[i] +
        state.idleSwing * (1 + i * 0.88);
      const lift = this.carry * (2 + 5 * u) + this.curl * (1 + 6 * u);
      // When seated the tail lies behind or beside the cushion. Sweep
      // it along the ground and keep vertical changes near the tip.
      const liftScale = standing + (1 - standing) * u * u * 0.34;
      return [
        level * standing * (this.carry * (1 - u) * 2.6 + 0.43 * swing),
        level * (liftScale * lift + standing * swing),
        level * (1 - 0.65 * standing) * swing * (0.28 + 0.72 * u),
      ];
    });

    const gaze = clamp(state.gaze, -1, 1);
    this.swivel = approach(this.swivel, gaze, dt, 0.16);
    const canTwitch =
      !still && !quiet && !tired && awake > 0.8 && !state.wiggle && !state.expression;
    if (!this.nextTwitch) this.nextTwitch = now + 5.8;
    const orient = Math.abs(gaze - this.swivel) > 0.46;
    if (
      canTwitch &&
      energy > 0 &&
      (now >= this.nextTwitch || (orient && now - this.twitchAt > 2.7))
    ) {
      this.lead = Math.abs(gaze) > 0.2 ? Math.sign(gaze) : -this.lead;
      this.twitchAt = now;
      this.nextTwitch = now + 10 - 4.5 * arousal + 1.9 * Math.sin(this.phase);
    }
    const attitude = subdued ? 15 : tenseMood ? 13 : interest ? -12 : joy ? -9 : warm ? 5 : 0;
    const pose =
      (attitude + (0.4 - arousal) * 8 - valence * 3 + (reading ? 4 : thinking ? -3 : 0)) *
      energy *
      (quiet ? 0.3 : 1) *
      (1 - state.expression);
    this.restAngle = approach(this.restAngle, pose, dt, 0.26);
    const forward = interest || listening ? 7 : tenseMood ? -9 : 0;
    this.forward = approach(this.forward, forward * vitality, dt, 0.21);
    const ears = [1, -1].map((s, k) => {
      const age = now - this.twitchAt;
      const twitch =
        this.lead === s
          ? (ease(age / 0.115) * ease((0.39 - age) / 0.23) -
              0.34 * ease((age - 0.21) / 0.18) * ease((0.66 - age) / 0.23)) *
            (7 + 7 * arousal) *
            energy
          : 0;
      const manual = 16 * this.wiggle * Math.sin(25 * now - 0.56 * k);
      const aim = s * this.swivel * (listening ? 6 : 4) * vitality;
      const bend = clamp(this.restAngle + aim + twitch + manual + state.ears[k], -29, 34);
      this.tips[k] = approach(this.tips[k], bend, dt, 0.083);
      return {
        bend: level * bend + (ctx.reduced ? 0 : (1 - awake) * 17),
        tip: level * this.tips[k],
        swivel: level * (this.forward + aim + state.perk[k] * 5),
      };
    });
    return { tail, ears };
  }
}
