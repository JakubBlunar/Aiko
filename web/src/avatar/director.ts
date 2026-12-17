import { Hands, SpeechMouth, readingBook, rubDuration, speechActive } from "./activities";
import { type IdlePreview, QuietMoments, stretchDuration, stretchPose } from "./quietMoments";
import type { BackchannelHint } from "@/types";
import { HairMotion } from "./hair";
import { EarTailMotion } from "./earTail";
import { Conversation } from "./conversation";
import { Interactions } from "./interactions";
import { SpeechGestures } from "./speechGestures";
import { Expressions, applyExpression, reservesHands } from "./expressions";
import {
  approach,
  clamp,
  curve,
  ease,
  effects,
  gestures,
  hints,
  isFacialCue,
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
  private expressions = new Expressions();
  private mouth = new SpeechMouth();
  private hands = new Hands();
  private quiet = new QuietMoments();
  private interactions = new Interactions();
  private conversation = new Conversation();
  private earTail = new EarTailMotion();
  private gestures = new SpeechGestures();
  private stretched = false;
  private stretch = stretchPose(0);
  private releasing?: { time: number; pose: ReturnType<typeof stretchPose> };
  private pulses = new Map<string, Action>();
  private motion?: Action;
  private reach?: Action & { lean: number };
  private arm?: Action;
  private hint?: Action;
  private pageFocus = 0;
  private eye = [0, 0];
  private head = [0, 0];
  private hair = new HairMotion();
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
  private chinRest = 0;
  private lean = 0;
  private joy = 0;
  private moodStrength = 0;
  private speaking = false;
  private seatedSway = 0;
  private glanceId = "";
  private glanceUntil = 0;
  private waveFrame = 0;
  private waveWeight = 0;
  private handsFree = 0;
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
    if (isFacialCue(name)) {
      return this.interactions.busy ||
        (this.arm && this.arm.name !== "wave" && this.arm.name !== "rest_chin") ||
        this.hands.busy ||
        readingBook(this.ctx)
        ? "face busy"
        : "";
    }
    const i = seats.indexOf(name as Seat);
    if (i >= 0) {
      if (this.ctx.pinned) return "pose locked";
      if (i && !this.ctx.seatAvailable) return "no seat";
      if (i === this.destination) return "already selected";
    }
    const social = name === "sip_tea" || name === "giggle";
    if (this.expressions.active && (social || ["rub_eyes", "hold_book", "stretch"].includes(name)))
      return "face busy";
    if (social || ["rest_chin", "wave", "rub_eyes", "hold_book", "stretch"].includes(name)) {
      if (this.interactions.busy) return "hands busy";
      if (social && (this.ctx.reduced || this.arm || this.mouthBusy() || this.motion || this.reach))
        return "gesture unavailable";
      if (this.arm?.name === "stretch" || this.releasing) return "stretching";
      if (["rub_eyes", "hold_book", "stretch"].includes(name) && (this.ctx.reduced || this.arm))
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

  private mouthBusy() {
    return (
      speechActive(this.ctx) ||
      this.ctx.composing ||
      this.ctx.thinking ||
      ["listening", "transcribing", "thinking"].includes(this.ctx.voice) ||
      this.ctx.activity === "thinking" ||
      this.pulses.has("lollipop") ||
      this.expression === "lollipop" ||
      active(this.ctx.accessories.lollipop)
    );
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
    } else if (isFacialCue(name)) {
      this.expressions.start(name, now);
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
    } else if (name === "sip_tea" || name === "giggle") {
      this.interactions.start(name, now);
    } else if (name === "stretch") {
      this.arm = action(stretchDuration);
      this.stretched = this.ctx.activity === "stretching";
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

  backchannel(name: BackchannelHint, now: number) {
    if (
      ["listening", "transcribing"].includes(this.ctx.voice) ||
      this.ctx.listenPosture === "lean_in"
    ) {
      this.conversation.hear(name, now);
      return;
    }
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
    this.quiet = new QuietMoments();
    this.interactions.suspend();
    this.conversation = new Conversation();
    this.earTail = new EarTailMotion();
    this.hair = new HairMotion();
    this.chinRest = 0;
    this.gestures = new SpeechGestures();
    this.stretch = stretchPose(0);
    this.releasing = undefined;
    this.pageFocus = 0;
    this.mouth = new SpeechMouth();
    this.expressions.clear();
    this.hipRest = undefined;
    this.hipAmount = 0;
    this.arm = this.motion = this.reach = this.hint = undefined;
    this.waveWeight = this.waveFrame = 0;
    this.handsFree = 0;
    this.pulses.clear();
    this.seatedSway = 0;
    this.last = undefined;
  }

  sample(now: number, ctx: Context, previewIdle?: IdlePreview) {
    const dt = this.last === undefined ? 1 : clamp(now - this.last, 0, 2);
    this.last = now;
    this.ctx = ctx;
    for (const [id, p] of this.pulses) if (now >= p.end) this.pulses.delete(id);
    if (this.arm && now >= this.arm.end) {
      if (this.arm.name === "stretch") this.stretch = stretchPose(0);
      this.arm = undefined;
    }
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
    const speaking = speechActive(ctx);
    const userSpeaking =
      ctx.listenPosture === "lean_in" ||
      ctx.voice === "transcribing" ||
      (ctx.voice === "listening" && !!ctx.hearing);
    const thinking =
      !speaking &&
      !userSpeaking &&
      (ctx.thinking || ctx.voice === "thinking" || ctx.activity === "thinking");
    const listening = !thinking && (ctx.composing || ctx.voice === "listening" || userSpeaking);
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
    // A world activity can last many minutes. Stretch once after settling.
    const stretching = ctx.activity === "stretching";
    if (!stretching) this.stretched = false;
    const engaged = listening || thinking || speaking;
    if (
      stretching &&
      !this.stretched &&
      !engaged &&
      !this.motion &&
      !this.reach &&
      !this.block("stretch")
    )
      this.cue({ name: "stretch", priority: "idle" }, now);
    if (
      this.arm?.name === "stretch" &&
      (ctx.reduced || (this.arm.priority === 1 && (!stretching || engaged)))
    )
      this.arm = undefined;
    // Release from the exact position at interruption, including mid-lift.
    if (this.arm?.name === "stretch") this.stretch = stretchPose(now - this.arm.start);
    else if (this.stretch.lift.some(Boolean)) {
      this.releasing ??= { time: now, pose: this.stretch };
      const { time, pose } = this.releasing;
      const weight = ctx.reduced ? 0 : 1 - ease((now - time) / 0.86);
      this.stretch = {
        lift: pose.lift.map((v) => v * weight),
        sway: pose.sway * weight,
        close: pose.close * weight,
      };
      if (!weight) this.releasing = undefined;
    }
    const stretch = this.stretch;
    const raised = Math.max(...stretch.lift);
    if (asleep || reading) this.expressions.clear();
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
        !raised &&
        !this.interactions.busy &&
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
    if (hint === "thoughtful") face["Brow lift"] = 0.44;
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
    this.mouth.apply(now, dt, ctx, face);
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
    const settled = !asleep && !route && !fold && this.fold < 0.1 && !raised;
    const facial = this.expressions.sample(now);
    const interaction = this.interactions.sample(now, {
      tea: ctx.activity === "making_tea" || ctx.activity === "drinking_tea",
      amused: reaction === "amused" && !this.expression && !tired && power > 0,
      listening,
      canPerk:
        !asleep &&
        !ctx.reduced &&
        !this.pulses.has("ear_wiggle") &&
        ctx.listenPosture !== "hold_still" &&
        ctx.listenPosture !== "give_space",
      free:
        settled &&
        !reading &&
        !this.arm &&
        !this.motion &&
        !this.reach &&
        !this.hands.busy &&
        !this.mouthBusy() &&
        !facial &&
        !face.candy,
      reduced: ctx.reduced,
    });
    const { cup, sip, giggle, laugh } = interaction;
    const free = settled && !this.interactions.busy;
    if (giggle) {
      face.Blush = Math.max(face.Blush || 0, 0.6 * giggle);
      face.Smile = Math.max(face.Smile || 0, 0.75 * giggle * (1 - (face.Grin || 0)));
    }
    if (sip) {
      face.Grin = (face.Grin || 0) * (1 - sip);
      face.Smile = (face.Smile || 0) * (1 - sip);
    }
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
        tired:
          tired && !facial && !listening && !thinking && !this.arm && !this.motion && !this.reach,
        manual: this.arm?.name === "rub_eyes" ? this.arm.start : undefined,
        canRub,
      },
      this.random,
    );
    const rubbing = Math.max(...rub);
    const attentive =
      free &&
      !speaking &&
      !reading &&
      !this.arm &&
      !this.hands.busy &&
      !this.reach &&
      !this.motion &&
      !facial &&
      !this.expression &&
      !face.candy &&
      power > 0;
    const turn = this.conversation.sample(
      now,
      ctx,
      !attentive ? "quiet" : thinking ? "think" : listening ? "listen" : "quiet",
      this.random,
    );
    if (!facial) {
      if (turn.lift) face["Brow lift"] = Math.max(face["Brow lift"] || 0, turn.lift);
      if (turn.brow && !face.Brow) face.Brow = turn.brow;
      if (turn.frown) face.Frown = Math.max(face.Frown || 0, turn.frown);
      if (turn.smile && !face.Frown) face.Smile = Math.max(face.Smile || 0, turn.smile);
    }
    this.chinRest = approach(this.chinRest, +(this.arm?.name === "rest_chin"), dt, 0.22);
    // A selected reaction can own the arms for one beat. Keep its face
    // when an existing hand pose, listening posture or reduced motion wins.
    const freeArms =
      free &&
      !listening &&
      !reading &&
      !this.arm &&
      !this.hands.busy &&
      !this.reach &&
      this.chinRest < 0.12 &&
      turn.ponder < 0.08 &&
      this.waveWeight < 0.05;
    const usesHands = facial && reservesHands(facial);
    const gesture = this.gestures.sample(
      now,
      dt,
      ctx,
      reaction,
      drive * (tired ? 0.52 : 1),
      freeArms && !usesHands,
      this.random,
    );
    this.handsFree = approach(this.handsFree, +freeArms, dt, 0.14);
    const waving = this.arm?.name === "wave";
    if (waving) this.waveFrame = clamp((now - this.arm!.start) * 24, 0, 120);
    this.waveWeight = waving ? 1 : approach(this.waveWeight, 0, dt, 0.085);
    const wave = this.waveWeight > 0.005 ? this.waveFrame : 0;
    const windowView = ctx.gazeClass === "window" || ctx.activity === "looking_outside";
    const retreating = ctx.listenPosture === "give_space" || ctx.listenPosture === "hold_still";
    const moment = this.quiet.sample(
      now,
      free &&
        !ctx.reduced &&
        !this.arm &&
        !this.hands.busy &&
        !engaged &&
        !lookUp &&
        !this.motion &&
        !this.reach &&
        !this.pulses.size &&
        !this.expression &&
        !facial &&
        !hint &&
        !ctx.gaze &&
        !windowView &&
        Math.abs(this.hipAmount) < 0.001 &&
        !retreating &&
        !tired &&
        !reading &&
        this.joy < 0.01 &&
        ctx.energy > 0 &&
        ["neutral", "calm", "content"].includes(reaction) &&
        ["", "idle", "resting", "relaxing"].includes(ctx.activity),
      this.random,
      current,
      previewIdle,
    );
    const pose = moment.lap ?? moment.upright;
    const gaze = asleep
      ? [0, -0.2]
      : listening && ctx.listenPosture === "hold_still"
        ? this.eye
        : listening && ctx.listenPosture === "give_space"
          ? [0, 0]
          : lookUp
            ? [0, 0.14 + turn.y]
            : cup
              ? [0, -0.52 * cup]
              : giggle
                ? [0.26 * giggle, -0.19 * giggle]
                : reading
                  ? [0, -0.44 * book]
                  : rubbing
                    ? [0, -0.28]
                    : thinking
                      ? [turn.x, turn.y]
                      : windowView
                        ? [0.68, 0.22]
                        : ctx.gazeClass === "rest" ||
                            ["watching_screens", "doodling", "napping"].includes(ctx.activity)
                          ? [0, -0.1]
                          : (ctx.gaze ?? [
                              0.09 * Math.sin(now * 1.12) + 0.74 * moment.glance + (pose?.x ?? 0),
                              0.05 * Math.cos(now * 1.6) +
                                0.28 * Math.abs(moment.glance) +
                                (pose?.y ?? 0),
                            ]);
    // Cascade from the selected look target, so deliberate glances, listening
    // and sleep retain ownership. Substep longer frames for the same lag when
    // the lab is stepped or the display refreshes slowly.
    const steps = Math.ceil(dt * 90);
    for (let step = 0; step < steps; step++) {
      const h = dt / steps;
      for (let i = 0; i < 2; i++) {
        this.eye[i] = approach(this.eye[i], clamp(gaze[i], -1, 1), h, 0.065);
        this.head[i] = approach(this.head[i], this.eye[i], h, 0.16);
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
        !moment.upright &&
        !route &&
        !usesHands &&
        !this.arm &&
        !raised &&
        !this.interactions.busy &&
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
    const perk = ctx.bodyClass === "perk" || stretching;
    const open = ctx.bodyClass === "open" || windowView;
    const settle =
      ctx.bodyClass === "settle" ||
      ["doodling", "snacking", "watching_screens"].includes(ctx.activity);
    this.lean = approach(
      this.lean,
      (listening
        ? retreating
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
    // A small weight shift remains visible without a pointer, even with an
    // open mic. Ease it away for directed poses and contact with props.
    const drifting =
      this.current &&
      !route &&
      !retreating &&
      !reading &&
      !this.arm &&
      !this.interactions.busy &&
      !ctx.reduced &&
      !ctx.gaze &&
      !thinking;
    this.seatedSway = approach(this.seatedSway, drifting ? awake * clamp(power) : 0, dt, 0.48);
    const sway = this.seatedSway * (0.9 * Math.sin(now * 0.79) + 0.42 * Math.sin(now * 1.21));
    spine[1] += sway;
    body[2] += 1.45 * sway;
    head[1] -= 0.62 * sway;
    head[0] += this.sleepy * 8 + this.chinRest * 5;
    const focus = !asleep && reading && !lookUp;
    this.pageFocus = approach(this.pageFocus, focus ? book : 0, dt, 0.18);
    head[0] += (this.pageFocus * 11 + rubbing * 7) * calm;
    head[1] += this.chinRest * 6 + (rub[0] - rub[1]) * 3;
    body[0] += rubbing * 2 - 5 * raised - 0.48 * moment.pitch;
    body[1] += 5 * stretch.sway - 2.4 * moment.shrug;
    head[0] += moment.pitch - 6 * raised + turn.pitch;
    head[1] += turn.tilt;
    body[0] += turn.lean;
    if (pose) {
      spine[0] += pose.forward * 0.56;
      body[0] += pose.forward * 0.44;
      head[0] += pose.pitch;
      head[1] += pose.tilt;
    }
    if (moment.lap) spine[1] += moment.lap.shift;
    if (moment.upright) {
      const transfer = moment.upright.shift * standing;
      balance[0] -= transfer * (1 - Math.abs(balance[0]));
      spine[1] -= 2.5 * transfer;
      body[2] += 4 * transfer;
    }
    head[1] += moment.tilt - 3 * stretch.sway;
    head[0] += 5 * cup - 4 * interaction.tip + 4 * giggle + 2.4 * laugh - 2 * interaction.perk[0];
    head[1] -= 6 * giggle + 2 * interaction.perk[1];
    body[0] += 2.8 * giggle + 2.3 * laugh + 1.2 * interaction.perk[1];
    body[2] += 3.2 * giggle;
    if (gesture) {
      const weight = Math.max(...gesture.lift) * gesture.strength;
      body[2] += gesture.side * weight * (gesture.kind === "open" ? 0.7 : 2.5);
      head[1] += gesture.side * weight * (gesture.kind === "offer" ? 4.5 : 1.2);
      body[0] += weight * (gesture.kind === "heart" ? 2 : 1.3 * gesture.accent);
    }
    if (motion?.name === "dh")
      body[1] += Math.sin((Math.PI * 2 * (now - motion.start)) / 2.983) * 1.6 * drive;
    const accent =
      ctx.reduced || ctx.listenPosture === "hold_still"
        ? 0
        : awake * clamp(power) * (1 - this.chinRest);
    if (facial) {
      applyExpression(face, facial, speechActive(ctx));
      body[0] += facial.lean * accent;
      head[0] += facial.pitch * accent;
      head[1] += facial.tilt * accent;
      head[2] += facial.turn * accent;
    }
    const earAccent = facial?.ears.map((v) => v * accent);
    const { ears, tail } = this.earTail.sample(now, dt, ctx, {
      reaction: facial?.name ?? interaction.name ?? reaction,
      tired: !!tired,
      reading,
      listening,
      thinking,
      speaking,
      standing,
      power,
      awake,
      expression: facial?.weight ?? 0,
      gaze: this.eye[0],
      perk: interaction.perk,
      ears: moment.ears.map(
        (v, k) => v + turn.ear + (earAccent?.[k] ?? 0) - interaction.perk[k] * 14 + laugh * 5,
      ),
      wag: [...this.pulses.values()].find((p) => p.name.startsWith("tail_")),
      wiggle: this.pulses.get("ear_wiggle"),
      tailCurl: !!face.tail,
      idleSwing: moment.tail,
    });
    const blink = ["wink_left", "wink_right"].map((k) => {
      const wink = this.pulses.get(k);
      return Math.max(
        this.sleepy,
        eyesClosed,
        facial?.close ?? 0,
        k === "wink_left" ? (facial?.wink ?? 0) : 0,
        moment.close,
        turn.blink,
        interaction.close,
        stretch.close,
        wink ? ease((now - wink.start) * 14) * ease((wink.end - now) * 9) : 0,
      );
    });
    const faceFrame = Math.floor(now * 24) % 288;
    const raisedRight =
      moment.upright?.side === -1 && (moment.upright.touch || moment.upright.reach);
    const waveEntry = current !== "stand" ? 32 : raisedRight ? 30 : 12;
    return {
      current,
      destination: seats[this.destination],
      route,
      outfit,
      face,
      blink,
      facial,
      expression: facial?.name || this.expression || override || effect,
      motion: motion?.name,
      wave,
      fold: this.fold,
      waveWeight: this.waveWeight,
      // The wave clip starts with the hand hanging at standing height.
      // A seated or raised hand meets it on the upswing.
      waveBlend: this.waveWeight * ease(wave / waveEntry) * ease((120 - wave) / 12),
      interaction,
      turn,
      gesture,
      arm: rubbing > 0 ? "rub_eyes" : (interaction.name ?? this.arm?.name),
      chin: this.chinRest,
      moment,
      stretch: stretch.lift,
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
      tail,
      ears,
      handAccent: usesHands ? this.handsFree * accent : 0,
      earAccent,
      eyes: this.eye.map((v, i) => {
        const look =
          (v * 0.84 - this.head[i] * 0.3) * (1 - this.pageFocus) + page[i] * this.pageFocus;
        if (!facial || !accent) return look;
        const offset = (i === 0 ? facial.x : facial.y) * accent;
        return look * (1 - Math.abs(offset)) + offset;
      }),
      hair: this.hair.sample(
        head.map((v, i) => v + body[i] + spine[i]),
        dt,
        ctx.reduced,
      ),
      idle: asleep || tired ? "Drowsy" : listening ? "Listening" : "Resting",
      // Keep blinking and facial idles independent of large body motion.
      faceFrame,
      idleFrame: ctx.reduced ? 0 : faceFrame,
      active: [...this.pulses.keys()],
      available: this.available(),
      reason: this.reason,
    };
  }
}
export type Frame = ReturnType<Director["sample"]>;
