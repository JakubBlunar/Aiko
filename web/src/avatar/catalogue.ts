/** Names describe a visible result. No clip names or model parameters on the wire. */
export const seats = ["stand", "sit", "sit_crossed"] as const;
export type Seat = (typeof seats)[number];
export type Outfit = "day" | "pajamas" | "pajamas_hooded";
export const effects = {
  blush: "Blush",
  sweat: "Sweat",
  dizzy: "Dizzy",
  question: "Question",
  cry: "Tears",
  angry_marks: "Shadow",
  grin: "Grin",
  stars: "Stars",
  eye_color_a: "Violet L",
  eye_color_b: "Violet R",
  lollipop: "candy",
  eyeglasses: "glasses",
  head_sunglasses: "shades",
  crossed_arms: "fold",
  cat_tail: "tail",
} as const;
export const gestures = [
  "wink_left",
  "wink_right",
  "ear_wiggle",
  "tail_wag",
  "tail_wag_slow",
  "tail_wag_fast",
  "tail_flick",
];
export const overlays = [...Object.keys(effects), ...gestures];
export const everydayCues = [
  "playful_wink",
  "side_eye",
  "oops",
  "all_ears",
  "sympathy",
  "aha",
  "little_shrug",
  "cheer_on",
  "grateful",
  "gentle_no",
  "peace_sign",
  "pinky_promise",
] as const;
export const facialCues = [
  "bashful",
  "skeptical",
  "pout",
  "beam",
  "awestruck",
  "smirk",
  "relieved",
  ...everydayCues,
] as const;
export type FacialCue = (typeof facialCues)[number];
export const isFacialCue = (name: string): name is FacialCue =>
  facialCues.some((key) => key === name);
export const poses = [
  "wave",
  "rest_chin",
  "rub_eyes",
  "hold_book",
  "stretch",
  "sip_tea",
  "giggle",
  ...seats,
  ...facialCues,
];
export const motionNames = ["nod", "shake", "bow", "dh", ...poses];
export type Cue = {
  name: string;
  duration?: number; // seconds
  priority?: "idle" | "normal" | "force";
};

export interface Context {
  outfit: Outfit;
  reaction: string;
  voice: string;
  speaking: boolean;
  speechText?: string;
  amplitude: number;
  composing: boolean;
  hearing?: boolean;
  inputLevel?: number;
  thinking: boolean;
  sleep: string;
  energy: number;
  lowEnergy?: boolean;
  arousal: number;
  valence: number;
  inertia: boolean;
  mood: string;
  activity: string;
  posture: string;
  attention: string;
  previewExpression?: string;
  bodyClass?: string;
  gazeClass?: string;
  listenPosture?: string;
  glance?: { id: string; remaining_ms: number } | null;
  affectTarget?: [number, number];
  expressionClass?: string;
  breathClass?: string;
  tone?: string;
  intensity?: string;
  accessories: Record<string, boolean | string>;
  gaze?: [number, number];
  reduced: boolean;
  seatAvailable: boolean;
  pinned?: Seat;
}

export const neutral: Context = {
  outfit: "day",
  reaction: "neutral",
  voice: "off",
  speaking: false,
  amplitude: 0,
  composing: false,
  thinking: false,
  sleep: "awake",
  energy: 1,
  arousal: 0.4,
  valence: 0,
  inertia: true,
  mood: "content",
  activity: "",
  posture: "",
  attention: "",
  accessories: {},
  reduced: false,
  seatAvailable: true,
};

// Translate old expression files at the boundary only. The controller also accepts
// native reaction and effect names, including ones with no 2D expression.
export const legacyExpressions: Record<string, string> = {
  bbt: "lollipop",
  dyj: "eyeglasses",
  h: "sweat",
  k: "cry",
  lh: "blush",
  lzx: "grin",
  mj: "head_sunglasses",
  sq: "angry_marks",
  wh: "question",
  xxy: "stars",
  y: "dizzy",
  yf: "pajamas_hooded",
  yfmz: "pajamas",
  yjys1: "eye_color_a",
  yjys2: "eye_color_b",
  zs1: "crossed_arms",
};
export const reactions: Record<string, string> = {
  amused: "grin",
  cheerful: "grin",
  playful: "crossed_arms",
  excited: "stars",
  enthusiastic: "stars",
  surprised: "question",
  curious: "question",
  warm: "blush",
  tender: "blush",
  gentle: "blush",
  wistful: "blush",
  concerned: "cry",
  sad: "cry",
  melancholy: "cry",
  confused: "dizzy",
  angry: "angry_marks",
  frustrated: "angry_marks",
  embarrassed: "blush",
  defiant: "head_sunglasses",
  smug: "grin",
  mischievous: "grin",
  content: "blush",
  proud: "grin",
  calm: "blush",
  nervous: "sweat",
  friendly: "blush",
  pouty: "angry_marks",
  sulky: "angry_marks",
};
export const hints: Record<string, string> = {
  agreement: "grin",
  amusement: "grin",
  surprise: "question",
  confused: "dizzy",
  concern: "blush",
  disagreement: "frown",
  thinking: "thoughtful",
};
export const clamp = (x: number, min = 0, max = 1) => Math.max(min, Math.min(max, x));
export function ease(x: number) {
  const t = clamp(x);
  return t * t * (3 - 2 * t);
}
export function approach(a: number, b: number, dt: number, seconds: number) {
  return b + (a - b) * Math.exp(-dt / seconds);
}
export function curve(keys: number[][], time: number) {
  for (let i = 1; i < keys.length; i++) {
    const [start, a] = keys[i - 1],
      [end, b] = keys[i];
    if (time <= end) return a + (b - a) * ease((time - start) / (end - start));
  }
  return keys[keys.length - 1][1];
}

export type Motion = { head: number[][]; axis: number; body?: number[][] };
export const motions: Record<string, Motion> = {
  nod: {
    axis: 0,
    head: [
      [0, 0],
      [0.3, 15],
      [0.6, -5],
      [1, 0],
    ],
  },
  shake: {
    axis: 2,
    head: [
      [0, 0],
      [0.35, -15],
      [0.7, 15],
      [1.05, -10],
      [1.4, 0],
    ],
  },
  bow: {
    axis: 0,
    head: [
      [0, 0],
      [0.3, 28],
      [0.9, 22],
      [1.5, 0],
    ],
    body: [
      [0, 0],
      [0.3, 8],
      [0.9, 6],
      [1.5, 0],
    ],
  },
  dh: {
    axis: 0,
    head: [
      [0, 0],
      [2.983, 0],
    ],
  },
};
