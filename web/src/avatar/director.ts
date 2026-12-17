import { Hands, SpeechMouth, readingBook, rubDuration, speechActive } from "./activities";
import {
  approach,
  clamp,
  curve,
  ease,
  effects,
  gestures,
  hints,
  legacyExpressions,
  motions,
  overlays,
  poses,
  reactions,
  seats,
  type Context,
  type Cue,
  type Seat,
} from "./catalogue";

type Action = { name: string; start: number; end: number; priority: number };
export type Route = { index: number; frame: number; length: number };
const lengths = [54, 74, 66, 48];
const priorities = { idle: 1, normal: 2, force: 3 };
const active = (value: string | boolean) => value === true || value === "true" || value === "on";
const has = (table: object, key: string) => Object.hasOwn(table, key);

/** One instance per display. All action times are monotonic seconds, independent of RAF rate. */
export class Director {
  private mouth = new SpeechMouth();
  private hands = new Hands();
  private pulses = new Map<string, Action>();
  private motion?: Action;
  private reach?: Action & { lean: number };
  private arm?: Action;
  private hint?: Action;
  private pageFocus = 0;
  private eye = [0, 0];
  private head = [0, 0];
  private locks = [0, 0];
  private torso = [0, 0];
  private weight = [0, 0];
  private last?: number;
  private world = "";
  private pin?: Seat;
  private destination = 0;
  private start = 0;
  private current = 0;
  private fold = 0;
  private sleepy = 0;
  private thinking = 0;
  private lean = 0;
  private joy = 0;
  private moodStrength = 0;
  private speaking = false;
  private lastIdle = 0;
  private glanceId = "";
  private glanceUntil = 0;
  private waveFrame = 0;
  private waveWeight = 0;
  private nextShift = 0;
  private hipRest?: { start: number; end: number; side: number };
  private hipSide = 1;
  private hipAmount = 0;
  private lastReaction = "";
  private expression = "";
  private reason = "";
  private ctx: Context;

  constructor(
    initial: Context,
    private readonly random = Math.random,
  ) {
    this.ctx = initial;
    this.speaking = initial.speaking;
  }

  private folded() {
    return (
      this.ctx.outfit === "day" &&
      (active(this.ctx.accessories.crossed_arms) ||
        this.pulses.has("crossed_arms") ||
        this.ctx.reaction === "playful" ||
        this.expression === "crossed_arms")
    );
  }

  available() {
    return poses.filter((name) => !this.block(name));
  }

  private glasses() {
    return (
      active(this.ctx.accessories.eyeglasses) ||
      this.pulses.has("eyeglasses") ||
      this.expression === "eyeglasses"
    );
  }

  private block(name: string) {
    if (this.ctx.sleep === "asleep") return "asleep";
    const i = seats.indexOf(name as Seat);
    if (i >= 0) {
      if (this.ctx.pinned) return "pose locked";
      if (i && !this.ctx.seatAvailable) return "no seat";
      if (i === this.destination) return "already selected";
    }
    if (name === "rest_chin" || name === "wave" || name === "rub_eyes" || name === "hold_book") {
      if ((name === "rub_eyes" || name === "hold_book") && (this.ctx.reduced || this.arm))
        return "hands unavailable";
      if (name === "rub_eyes" && (this.glasses() || speechActive(this.ctx))) return "eyes busy";
      if (this.leg || this.current !== this.destination) return "changing posture";
      if (
        this.folded() ||
        this.fold > 0.1 ||
        this.hands.busy ||
        readingBook(this.ctx) ||
        this.arm?.name === "hold_book" ||
        this.arm?.name === "rub_eyes"
      )
        return "hands busy";
      if (name === "rest_chin" && !this.current) return "sit first";
    }
    return "";
  }

  // Events are submitted once. Sampling never replays store values on a remount.
  cue(cue: Cue, now: number) {
    const { name } = cue;
    const priority = priorities[cue.priority ?? "normal"];
    const action = (duration: number): Action => ({
      name,
      start: now,
      end: now + duration,
      priority,
    });
    this.reason = this.block(name);
    if (this.reason) return false;
    const index = seats.indexOf(name as Seat);
    if (index >= 0) {
      this.request(index, now);
    } else if (has(motions, name)) {
      if (
        this.motion &&
        now < this.motion.end &&
        priority < 3 &&
        priority <= this.motion.priority &&
        this.motion.name !== "dh"
      ) {
        this.reason = "motion busy";
        return false;
      }
      this.motion = action(motions[name].head.at(-1)![0]);
    } else if (name === "hold_book" || name === "rub_eyes") {
      this.arm = action(name === "hold_book" ? 16 : rubDuration);
    } else if (name === "wave" || name === "rest_chin") {
      if (this.arm && now < this.arm.end && priority < this.arm.priority) {
        this.reason = "arm busy";
        return false;
      }
      this.arm = action(name === "wave" ? 5 : 4.5);
    } else if (overlays.includes(name)) {
      if (name === "crossed_arms" && this.ctx.outfit !== "day") {
        this.reason = "outfit";
        return false;
      }
      if (name.startsWith("tail_"))
        for (const id of gestures) {
          if (id.startsWith("tail_")) this.pulses.delete(id);
        }
      this.pulses.set(name, action(clamp(cue.duration ?? 1.5, 0.05, 30)));
    } else {
      this.reason = "unknown action";
      return false;
    }
    return true;
  }

  // Studio pins an expression, production uses semantic reactions.
  preview(name: string) {
    this.expression = has(legacyExpressions, name) ? legacyExpressions[name] : "";
  }

  backchannel(name: string, now: number) {
    if (has(hints, name))
      this.hint = { name: hints[name], start: now, end: now + 1.6, priority: 1 };
  }

  touch(amount: number, duration: number, now: number) {
    this.reach = {
      name: "reach",
      lean: clamp(amount, -10, 10),
      start: now,
      end: now + duration,
      priority: 2,
    };
  }

  private request(index: number, now: number) {
    if (!this.leg && this.current === this.destination) this.start = now;
    this.destination = index;
    // Land at the next supported endpoint before reversing.
  }

  private leg?: { target: number; index: number };
  private route(now: number): Route | null {
    if (this.ctx.reduced) {
      this.current = this.destination;
      this.leg = undefined;
    }
    while (this.leg || this.current !== this.destination) {
      const up = this.destination > this.current;
      this.leg ??= {
        target: this.current + (up ? 1 : -1),
        index: up ? this.current : 4 - this.current,
      };
      const { index, target } = this.leg,
        length = lengths[index];
      const frame = Math.max(0, now - this.start) * 24;
      if (frame < length) return { index, length, frame };
      this.current = target;
      this.start += length / 24;
      this.leg = undefined;
    }
    return null;
  }

  // A low-priority standing habit. The clock starts on the first quiet frame,
  // so a long conversation or a seat change never queues a late gesture.
  private restHand(now: number, dt: number, free: boolean) {
    if (!free) this.hipRest = undefined;
    else if (!this.hipRest || now >= this.hipRest.end) {
      const start = now + (this.hipRest ? 22 + this.random() * 18 : 10 + this.random() * 6);
      this.hipRest = { start, end: start + 6 + this.random() * 3, side: this.hipSide };
    }
    if (!this.hipRest || now < this.hipRest.start) {
      this.hipAmount = approach(this.hipAmount, 0, dt, 0.19);
      return Math.abs(this.hipAmount) < 0.001 ? 0 : this.hipAmount;
    }
    const { start, end, side } = this.hipRest;
    this.hipSide = -side;
    this.hipAmount = side * ease((now - start) / 1.25) * ease((end - now) / 1.4);
    return this.hipAmount;
  }

  suspend() {
    this.hands = new Hands();
    this.pageFocus = 0;
    this.mouth = new SpeechMouth();
    this.hipRest = undefined;
    this.hipAmount = 0;
    this.arm = this.motion = this.reach = this.hint = undefined;
    this.waveWeight = this.waveFrame = 0;
    this.pulses.clear();
    this.last = undefined;
  }

  sample(now: number, ctx: Context) {
    const dt = this.last === undefined ? 1 : clamp(now - this.last, 0, 2);
    this.last = now;
    this.ctx = ctx;
    for (const [id, p] of this.pulses) if (now >= p.end) this.pulses.delete(id);
    if (this.arm && now >= this.arm.end) this.arm = undefined;
    if (this.motion && now >= this.motion.end) this.motion = undefined;
    if (this.reach && now >= this.reach.end) this.reach = undefined;
    const asleep = ctx.sleep === "asleep";
    const tired =
      ctx.lowEnergy ||
      ctx.tone === "drowsy" ||
      ctx.expressionClass === "drowsy" ||
      ctx.activity === "napping" ||
      ctx.sleep === "winding_down" ||
      ctx.reaction === "tired" ||
      ctx.mood === "tired";
    const listening = ctx.composing || ["listening", "transcribing"].includes(ctx.voice);
    const thinking =
      (ctx.thinking && !ctx.speaking) || ctx.voice === "thinking" || ctx.activity === "thinking";
    const worldReading = readingBook(ctx);
    const sitting = ["seated", "sitting", "curled_up", "cross_legged"].includes(ctx.posture);
    const world = ctx.posture + "|" + ctx.seatAvailable;
    if (world !== this.world || ctx.pinned !== this.pin) {
      this.world = world;
      this.pin = ctx.pinned;
      const pos = ctx.pinned
        ? seats.indexOf(ctx.pinned)
        : sitting
          ? ctx.posture === "cross_legged"
            ? 2
            : 1
          : 0;
      this.request(ctx.seatAvailable ? pos : 0, now);
    }
    const route = this.route(now);
    const current = seats[this.current];
    if (
      asleep ||
      route ||
      this.folded() ||
      worldReading ||
      (ctx.reduced && (this.arm?.name === "rub_eyes" || this.arm?.name === "hold_book"))
    )
      this.arm = undefined;
    const reading = worldReading || this.arm?.name === "hold_book";
    if (asleep) {
      this.pulses.clear();
      this.reach = this.hint = this.motion = undefined;
    }
    if (!this.nextShift) this.nextShift = now + 35 + this.random() * 55;
    if (now >= this.nextShift) {
      this.nextShift = now + 35 + this.random() * 55;
      if (
        !ctx.reduced &&
        !ctx.pinned &&
        !route &&
        this.current &&
        !this.arm &&
        !asleep &&
        !ctx.speaking &&
        !listening &&
        !thinking &&
        !reading &&
        ctx.mood === "content" &&
        ctx.arousal < 0.55 &&
        this.random() < 0.45
      )
        this.request(3 - this.current, now);
    }
    if (ctx.speaking && !this.speaking && !ctx.reduced)
      this.cue({ name: "nod", priority: "idle" }, now);
    this.speaking = ctx.speaking;
    const tone = ctx.tone && ctx.tone !== "neutral" ? ctx.tone : ctx.expressionClass;
    const reaction = ctx.reaction === "neutral" && tone && tone !== "none" ? tone : ctx.reaction;
    const excitement = ["excited", "enthusiastic"].includes(reaction);
    const power =
      clamp(ctx.energy, 0, 1.5) *
      (ctx.intensity === "low" ? 0.4 : ctx.intensity === "mid" ? 0.7 : 1);
    const calm = ctx.reduced ? 0.15 : 1;
    const drive = power * calm;
    const target = asleep ? 1 : ctx.sleep === "winding_down" ? 0.55 : 0;
    this.sleepy = approach(
      this.sleepy,
      target,
      dt,
      target ? 0.55 : ctx.sleep === "woken" ? 1.3 : 0.52,
    );
    const awake = 1 - this.sleepy;
    const friction = ctx.inertia ? 0.25 : 0.1;
    const mismatch =
      ctx.inertia && ctx.affectTarget
        ? Math.hypot(ctx.affectTarget[0] - ctx.valence, ctx.affectTarget[1] - ctx.arousal)
        : 0;
    if (this.lastReaction !== reaction) {
      this.lastReaction = reaction;
      this.moodStrength = 0;
    }
    this.moodStrength = approach(
      this.moodStrength,
      (0.78 + 0.22 * ctx.arousal) * power * (1 - 0.38 * clamp(mismatch)),
      dt,
      friction,
    );
    const scale = clamp(this.moodStrength) * awake;
    const face: Record<string, number> = {};
    const apply = (name: string, amount = 1) => {
      if (!has(effects, name)) return;
      const id = effects[name as keyof typeof effects];
      face[id] = Math.max(face[id] ?? 0, amount);
    };
    const effect = has(reactions, reaction) ? reactions[reaction] : reaction;
    const hint = this.hint && this.hint.end > now ? this.hint.name : "";
    const override = thinking || listening ? "" : hint;
    apply(
      this.expression || override || (listening || thinking ? "" : effect),
      this.expression ? 1 : scale,
    );
    if (hint === "frown") face.Frown = 0.45;
    if (thinking || hint === "thoughtful") face["Brow lift"] = 0.44;
    for (const name of this.pulses.keys()) apply(name);
    for (const [name, value] of Object.entries(ctx.accessories)) if (active(value)) apply(name);
    const eye = ctx.accessories.eye_color;
    if (eye === "both_purple" || eye === "left_purple") face["Violet L"] = 1;
    if (eye === "both_purple" || eye === "right_purple") face["Violet R"] = 1;
    if (ctx.expressionClass === "soft" || ctx.valence > 0.25) face.Smile = 0.26 * scale;
    if (face.Tears || face.Shadow) {
      face.Brow = face.Shadow ? 0.86 : -0.8;
      face.Frown = 0.75;
      face.Smile = 0;
    }
    if (face.Question) face["Brow lift"] = 0.6;
    if (face.Dizzy) {
      face.Stars = 0;
      face["Violet L"] = face["Violet R"] = 0;
    }
    this.mouth.apply(now, ctx, face);
    if (speechActive(ctx)) this.pulses.delete("grin");
    face.Sleepy = Math.max(tired ? 0.32 : 0, this.sleepy);
    const outfit =
      this.expression === "pajamas" || this.expression === "pajamas_hooded"
        ? this.expression
        : ctx.outfit;
    const fold = outfit === "day" && (this.folded() || !!face.fold) && !route;
    this.fold = approach(this.fold, +fold, dt, 0.13);
    if (!ctx.glance?.id) this.glanceUntil = 0;
    else if (ctx.glance.id !== this.glanceId) {
      this.glanceId = ctx.glance.id;
      this.glanceUntil = now + clamp(ctx.glance.remaining_ms / 1000, 0, 0.9);
    }
    if (asleep || listening || thinking || ctx.speaking) this.glanceUntil = 0;
    const attention = ctx.attention === "user" || ctx.gazeClass === "user_eye_contact";
    const lookUp = listening || ctx.speaking || attention || this.glanceUntil > now;
    const free = !asleep && !route && !fold && this.fold < 0.1;
    const canRub =
      free && !reading && !ctx.reduced && !this.glasses() && !face.glasses && !speechActive(ctx);
    if (this.arm?.name === "rub_eyes" && !canRub) this.arm = undefined;
    const { book, page, rub, rubTime, eyesClosed } = this.hands.sample(
      now,
      dt,
      {
        book: free && reading,
        reading: reading && !lookUp,
        reduced: ctx.reduced,
        tired: tired && !listening && !thinking && !this.arm && !this.motion && !this.reach,
        manual: this.arm?.name === "rub_eyes" ? this.arm.start : undefined,
        canRub,
      },
      this.random,
    );
    const rubbing = Math.max(...rub);
    const autonomous =
      thinking &&
      !this.hands.busy &&
      this.current &&
      !reading &&
      !this.arm &&
      !route &&
      !fold &&
      !ctx.reduced &&
      !asleep &&
      !ctx.speaking;
    this.thinking = approach(
      this.thinking,
      +(!!autonomous || this.arm?.name === "rest_chin"),
      dt,
      0.22,
    );
    const waving = this.arm?.name === "wave";
    if (waving) this.waveFrame = clamp((now - this.arm!.start) * 24, 0, 120);
    this.waveWeight = waving ? 1 : approach(this.waveWeight, 0, dt, 0.085);
    const wave = this.waveWeight > 0.005 ? this.waveFrame : 0;
    const windowView = ctx.gazeClass === "window" || ctx.activity === "looking_outside";
    const gaze = asleep
      ? [0, -0.2]
      : listening && ctx.listenPosture === "hold_still"
        ? this.eye
        : listening && ctx.listenPosture === "give_space"
          ? [0, 0]
          : lookUp
            ? [0, 0.14]
            : reading
              ? [0, -0.44 * book]
              : rubbing
                ? [0, -0.28]
                : thinking
                  ? [0.42, 0.25]
                  : windowView
                    ? [0.68, 0.22]
                    : ctx.gazeClass === "rest" ||
                        ["watching_screens", "doodling", "napping"].includes(ctx.activity)
                      ? [0, -0.1]
                      : (ctx.gaze ?? [0.09 * Math.sin(now * 1.12), 0.05 * Math.cos(now * 1.6)]);
    // Cascade from the selected look target, so deliberate glances, listening
    // and sleep retain ownership. Substep longer frames for the same lag when
    // the lab is stepped or the display refreshes slowly.
    const steps = Math.ceil(dt * 90);
    for (let step = 0; step < steps; step++) {
      const h = dt / steps;
      for (let i = 0; i < 2; i++) {
        this.eye[i] = approach(this.eye[i], clamp(gaze[i], -1, 1), h, 0.065);
        this.head[i] = approach(this.head[i], this.eye[i], h, 0.16);
        this.locks[i] = approach(this.locks[i], this.head[i], h, 0.33);
        this.torso[i] = approach(this.torso[i], this.head[i], h, 0.21);
        // Ignore small eye movements before committing weight to one leg.
        const magnitude = Math.abs(this.torso[i]);
        const target = this.torso[i] * ease((magnitude - 0.09) / 0.34);
        this.weight[i] = approach(this.weight[i], target, h, 0.19);
      }
    }
    // Give the authored leg animation full control between the standing
    // endpoints. Both the approach and the return start at the idle weight.
    const standing = !route
      ? +(current === "stand")
      : route.index === 0
        ? ease(1 - route.frame / 10)
        : route.index === 3
          ? ease(1 - (route.length - route.frame) / 10)
          : 0;
    const balance = this.weight.map((v) => v * standing * awake * (ctx.reduced ? 0 : 1));
    const [x, y] = this.torso.map((v) => v * calm * awake * (0.42 + 0.58 * standing));
    const spine = [-1.6 * y, 2.8 * x, 3.4 * x];
    const body = [-2.4 * y, 0.8 * x, 5.6 * x];
    const handOnHip = this.restHand(
      now,
      dt,
      !this.current &&
        !route &&
        !this.arm &&
        !fold &&
        !reading &&
        !this.hands.busy &&
        !tired &&
        !asleep &&
        !ctx.reduced &&
        !ctx.speaking &&
        !listening &&
        !thinking &&
        !excitement &&
        !this.motion &&
        !this.reach,
    );
    // Settle onto the supporting leg, leaving space for a simultaneous gaze shift.
    const settleHip = handOnHip * standing * (ctx.reduced ? 0 : awake);
    balance[0] -= 0.56 * settleHip * (1 - Math.abs(balance[0]));
    spine[1] -= 1.15 * settleHip;
    body[2] += 1.6 * settleHip;
    const motion = this.motion;
    const head = [-6 * this.head[1], -1.6 * this.head[0], 10 * this.head[0]].map(
      (v) => v * calm * awake,
    );
    // Keep the eyes level as the trunk leans under the head.
    head[1] -= 3.2 * x;
    if (motion && !asleep) {
      const clip = motions[motion.name],
        t = now - motion.start;
      head[clip.axis] += curve(clip.head, t) * 0.77 * calm;
      if (clip.body) body[0] += curve(clip.body, t) * calm;
    }
    this.joy = approach(this.joy, excitement ? drive * awake : 0, dt, 0.24);
    const slouch =
      tired || ctx.bodyClass === "slump" || ctx.posture === "lying" || ctx.valence < -0.5;
    const lean =
      ctx.bodyClass === "lean_in" || ctx.posture === "leaning" || ctx.activity === "tinkering";
    const perk = ctx.bodyClass === "perk" || ctx.activity === "stretching";
    const open = ctx.bodyClass === "open" || windowView;
    const retreat = ctx.listenPosture === "give_space" || ctx.listenPosture === "hold_still";
    const settle =
      ctx.bodyClass === "settle" ||
      ["doodling", "snacking", "watching_screens"].includes(ctx.activity);
    this.lean = approach(
      this.lean,
      (listening
        ? retreat
          ? 0
          : 4
        : slouch
          ? 3
          : reading
            ? 5
            : lean
              ? 4
              : perk
                ? -3
                : open
                  ? -2
                  : settle
                    ? 1.5
                    : 0) * drive,
      dt,
      0.3,
    );
    const reach = this.reach;
    if (reach) {
      const amount =
        reach.lean *
        Math.sin((Math.PI * (now - reach.start)) / (reach.end - reach.start)) *
        awake *
        calm;
      body[0] += amount;
      head[0] += 0.32 * amount;
    }
    const breath = Math.sin(
      now *
        (asleep || ctx.breathClass === "quiet"
          ? 0.68
          : ctx.breathClass === "slow" || reading || thinking
            ? 0.95
            : 1.45),
    );
    body[0] += this.lean + this.joy * 3.5 + breath * 0.72 * drive + this.sleepy * 3;
    head[0] += this.sleepy * 8 + this.thinking * 5;
    const focus = !asleep && reading && !lookUp;
    this.pageFocus = approach(this.pageFocus, focus ? book : 0, dt, 0.18);
    head[0] += (this.pageFocus * 11 + rubbing * 7) * calm;
    head[1] += this.thinking * 6 + (rub[0] - rub[1]) * 3;
    body[0] += rubbing * 2;
    if (motion?.name === "dh")
      body[1] += Math.sin((Math.PI * 2 * (now - motion.start)) / 2.983) * 1.6 * drive;
    const ears = this.pulses.get("ear_wiggle");
    const tail = [...this.pulses.values()].find((p) => p.name.startsWith("tail_"));
    const tailRate = tail?.name === "tail_wag_fast" ? 10 : tail?.name === "tail_wag_slow" ? 3 : 6;
    const tailTime = tail ? now - tail.start : 0;
    const tailWeight = tail ? ease(tailTime * 9) * ease((tail.end - now) * 6) : 0;
    const tailPose = Array.from({ length: 6 }, (_, i) => {
      const phase = tailTime * tailRate - i * 0.55;
      const swing =
        tail?.name === "tail_flick"
          ? Math.sin(phase * 1.6) * Math.exp(-2 * tailTime) * 28
          : Math.sin(phase) * 8;
      return (
        (drive * 2.7 * Math.sin(now * 1.6 - i * 0.54) +
          tailWeight * swing +
          (face.tail && i === 0 ? 9 : 0)) *
        awake *
        calm
      );
    });
    const blink = ["wink_left", "wink_right"].map((k) => {
      const wink = this.pulses.get(k);
      return Math.max(
        this.sleepy,
        eyesClosed,
        wink ? ease((now - wink.start) * 14) * ease((wink.end - now) * 9) : 0,
      );
    });
    this.lastIdle = ctx.reduced ? 0 : now;
    return {
      current,
      destination: seats[this.destination],
      route,
      outfit,
      face,
      blink,
      expression: this.expression || override || effect,
      motion: motion?.name,
      wave,
      fold: this.fold,
      waveWeight: this.waveWeight,
      waveBlend: this.waveWeight * ease(wave / 12) * ease((120 - wave) / 12),
      arm: rubbing > 0 ? "rub_eyes" : this.arm?.name,
      chin: this.thinking,
      book,
      rub,
      rubTime,
      pageFocus: this.pageFocus,
      joy: this.joy,
      head,
      body,
      spine,
      balance,
      standing,
      handOnHip: ctx.reduced ? 0 : handOnHip,
      armTime: ctx.reduced ? 0 : now,
      tail: tailPose,
      ear: (ears ? Math.sin(25 * (now - ears.start)) * 16 : 0) - this.sleepy * 13 + this.joy * 5,
      eyes: this.eye.map(
        (v, i) => (v * 0.84 - this.head[i] * 0.3) * (1 - this.pageFocus) + page[i] * this.pageFocus,
      ),
      hair: this.head.map((v, i) => (v - this.locks[i]) * calm),
      idle: asleep || tired ? "Drowsy" : listening ? "Listening" : "Resting",
      idleFrame: Math.floor(this.lastIdle * 24) % 288,
      active: [...this.pulses.keys()],
      available: this.available(),
      reason: this.reason,
    };
  }
}
export type Frame = ReturnType<Director["sample"]>;
