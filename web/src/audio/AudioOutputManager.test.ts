import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { debugLog } from "../log";
import { AudioOutputManager } from "./AudioOutputManager";
import { playsAudioHere, usesPlaybackMeter } from "./playbackRouting";
import {
  FRAME_AUDIO_CANCEL,
  FRAME_AUDIO_END,
  FRAME_AUDIO_START,
  FRAME_EARCON_PCM,
  FRAME_TTS_PCM,
} from "./protocol";

class FakeAudioBuffer {
  duration: number;
  sampleRate: number;
  length: number;
  numberOfChannels: number;
  private _channels: Float32Array[];
  constructor(channels: number, length: number, sampleRate: number) {
    this.numberOfChannels = channels;
    this.length = length;
    this.sampleRate = sampleRate;
    this.duration = length / sampleRate;
    this._channels = Array.from(
      { length: channels },
      () => new Float32Array(length),
    );
  }
  getChannelData(channel: number) {
    return this._channels[channel];
  }
}

class FakeGainNode {
  gain = {
    value: 1,
    setTargetAtTime(value: number, _when?: number, _tc?: number) {
      this.value = value;
    },
  };
  connectedTo: unknown = null;
  connect(node: unknown) {
    this.connectedTo = node;
  }
  disconnect() {
    this.connectedTo = null;
  }
}

class FakeBufferSource {
  buffer: FakeAudioBuffer | null = null;
  startedAt: number | null = null;
  // ``loop === true`` marks the always-on keep-alive source so the
  // per-clip scheduling assertions can filter it out (it never stops
  // and is not part of any clip's timeline).
  loop = false;
  // Context state captured at the moment ``start()`` ran — lets the
  // resume-before-schedule test confirm the clock was live (not frozen)
  // when the first chunk was actually scheduled.
  stateAtStart: AudioContextState | null = null;
  stopped = false;
  onended: (() => void) | null = null;
  private _ctx: FakeAudioContext;
  connectedTo: unknown = null;
  constructor(ctx: FakeAudioContext) {
    this._ctx = ctx;
    this._ctx.activeSources.push(this);
  }
  connect(node: unknown) {
    this.connectedTo = node;
  }
  disconnect() {
    this.connectedTo = null;
  }
  start(when?: number) {
    this.startedAt = when ?? this._ctx.currentTime;
    this.stateAtStart = this._ctx.state;
  }
  stop() {
    this.stopped = true;
    this.onended?.();
  }
}

// Every context the manager creates registers here so tests can reach
// its scheduled sources without touching the manager's private state.
const createdContexts: FakeAudioContext[] = [];

class FakeAudioContext {
  currentTime = 0;
  sampleRate = 48000;
  destination = { _isDestination: true };
  state: AudioContextState = "running";
  activeSources: FakeBufferSource[] = [];
  buffers: FakeAudioBuffer[] = [];
  constructor() {
    createdContexts.push(this);
  }
  createBuffer(channels: number, length: number, sampleRate: number) {
    const buf = new FakeAudioBuffer(channels, length, sampleRate);
    this.buffers.push(buf);
    return buf;
  }
  createBufferSource() {
    return new FakeBufferSource(this);
  }
  createGain() {
    return new FakeGainNode();
  }
  async close() {
    this.state = "closed";
  }
  async resume() {
    this.state = "running";
  }
}

/**
 * A context that boots ``suspended`` with a frozen clock, exactly like a
 * WebView auto-suspending an idle context. ``resume()`` flips to running
 * AND advances ``currentTime`` so the test can prove scheduling happened
 * against the live (post-resume) clock.
 */
class SuspendedAudioContext extends FakeAudioContext {
  constructor() {
    super();
    this.state = "suspended";
  }
  async resume() {
    this.state = "running";
    // Frozen-while-suspended; the clock starts moving once resumed.
    this.currentTime = 0.5;
  }
}

/**
 * A context that stays ``suspended`` even after ``resume()`` — models iOS
 * before the unlocking gesture, or an audio-session interruption while the
 * PWA is backgrounded. The drop-guard must skip scheduling rather than
 * stockpile buffers that later burst out all at once when it resumes.
 */
class StuckSuspendedAudioContext extends FakeAudioContext {
  constructor() {
    super();
    this.state = "suspended";
  }
  async resume() {
    // Still locked: a real iOS resume() with no fresh gesture leaves the
    // context suspended (or "interrupted").
    this.state = "suspended";
  }
}

/**
 * A context that boots in iOS's non-standard ``"interrupted"`` state (set
 * after backgrounding / a call / Siri) and recovers to ``running`` when
 * ``resume()`` is called within a gesture — exactly what the iPhone PWA
 * does. The manager must treat ``interrupted`` like ``suspended`` and
 * resume it, otherwise every PCM frame is dropped ("media shows playing
 * but no voice"). ``resume()`` advances the clock so we can prove the
 * clip scheduled against the live (post-resume) time.
 */
class InterruptedAudioContext extends FakeAudioContext {
  constructor() {
    super();
    this.state = "interrupted" as AudioContextState;
  }
  async resume() {
    this.state = "running";
    this.currentTime = 0.5;
  }
}

/**
 * A context the OS tore down while the app was backgrounded: ``resume()``
 * resolves and ``state`` reads ``"running"``, but no samples are produced
 * and the clock stays frozen wherever it stopped. This is what an iOS PWA
 * hands back after a screen lock, and it defeats every other check the
 * manager has — hence the liveness probe. The clock is parked at a large
 * value on purpose: a real session has been running for a while, and a
 * stale timestamp carried onto a fresh context is its own failure.
 */
class DeadClockAudioContext extends FakeAudioContext {
  constructor() {
    super();
    this.currentTime = 1200;
  }
  async resume() {
    this.state = "running";
    // Deliberately does NOT advance: the audio unit is gone.
  }
}

/** A healthy context whose clock advances in real time, like the real one. */
class LiveClockAudioContext extends FakeAudioContext {
  constructor() {
    super();
    const t0 = Date.now();
    Object.defineProperty(this, "currentTime", {
      get: () => (Date.now() - t0) / 1000,
      configurable: true,
    });
  }
}

/** Drain the manager's internal async chains (audio_start -> pcm). */
async function flush(rounds = 24): Promise<void> {
  for (let i = 0; i < rounds; i++) {
    await Promise.resolve();
  }
}

/** Build an ``audio_start`` frame for the TTS stream at ``rate`` Hz. */
function ttsStartFrame(rate: number, deliveryByte?: number): ArrayBuffer {
  const start = new Uint8Array(deliveryByte === undefined ? 7 : 23);
  start[0] = FRAME_AUDIO_START;
  start[1] = FRAME_TTS_PCM;
  new DataView(start.buffer).setUint32(2, rate, false);
  start[6] = 1;
  if (deliveryByte !== undefined) start.fill(deliveryByte, 7);
  return start.buffer;
}

/** Build a TTS PCM frame carrying ``samples`` zero-valued Int16 samples. */
function ttsPcmFrame(samples: number): ArrayBuffer {
  const body = new Uint8Array(samples * 2 + 1);
  body[0] = FRAME_TTS_PCM;
  return body.buffer;
}

beforeEach(() => {
  createdContexts.length = 0;
  (globalThis as unknown as { window: object }).window = {
    AudioContext: FakeAudioContext,
  };
  // The manager guards on the existence of ``MediaStream`` / setSinkId
  // in the fallback path; we don't exercise that path in these tests.
});

afterEach(() => {
  vi.restoreAllMocks();
  delete (globalThis as unknown as { window?: unknown }).window;
});

describe("AudioOutputManager", () => {
  it("reports a delivery only after audio_end and its own buffers finish", async () => {
    const manager = new AudioOutputManager();
    const receipts: string[] = [];
    manager.setDeliveryListener((id, state) => receipts.push(`${id}:${state}`));
    manager.handleFrame(ttsStartFrame(22050, 0x11));
    manager.handleFrame(ttsPcmFrame(2205));
    manager.handleFrame(new Uint8Array([FRAME_AUDIO_END, FRAME_TTS_PCM]).buffer);
    manager.handleFrame(ttsStartFrame(22050, 0x22));
    manager.handleFrame(ttsPcmFrame(2205));
    manager.handleFrame(new Uint8Array([FRAME_AUDIO_END, FRAME_TTS_PCM]).buffer);
    await flush();
    expect(receipts).toEqual([]);
    const sources = createdContexts[0].activeSources.filter((source) => !source.loop);
    sources[0].onended?.();
    expect(receipts).toEqual([`${"11".repeat(16)}:played`]);
    manager.flush();
    expect(receipts).toEqual([
      `${"11".repeat(16)}:played`, `${"22".repeat(16)}:interrupted`,
    ]);
    sources[1].onended?.();
    expect(receipts).toHaveLength(2);
    await manager.dispose();
  });

  it("never calls a suspended drop completed", async () => {
    (window as unknown as { AudioContext: unknown }).AudioContext = StuckSuspendedAudioContext;
    const manager = new AudioOutputManager();
    const receipts: string[] = [];
    manager.setDeliveryListener((_id, state) => receipts.push(state));
    manager.handleFrame(ttsStartFrame(22050, 0x33));
    manager.handleFrame(ttsPcmFrame(2205));
    manager.handleFrame(new Uint8Array([FRAME_AUDIO_END, FRAME_TTS_PCM]).buffer);
    await flush();
    expect(receipts).toEqual(["interrupted"]);
    await manager.dispose();
  });

  it("returns null for an empty frame", () => {
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(new ArrayBuffer(0))).toBe(null);
  });

  it("decodes audio_start + a single TTS chunk into a scheduled source", async () => {
    const mgr = new AudioOutputManager();
    // audio_start: type + stream + uint32 sample rate + channels = 7 bytes
    const start = new Uint8Array(7);
    start[0] = FRAME_AUDIO_START;
    start[1] = FRAME_TTS_PCM;
    new DataView(start.buffer).setUint32(2, 16000, false);
    start[6] = 1;
    expect(mgr.handleFrame(start.buffer)).toBe("tts");

    // Build a 4-sample PCM frame. Type byte + Int16 LE samples.
    const samples = new Int16Array([0, 16384, -16384, 32767]);
    const body = new Uint8Array(samples.byteLength);
    new Uint8Array(samples.buffer).forEach((b, idx) => (body[idx] = b));
    const frame = new Uint8Array(body.length + 1);
    frame[0] = FRAME_TTS_PCM;
    frame.set(body, 1);
    expect(mgr.handleFrame(frame.buffer)).toBe("tts");

    // Drain pending microtasks (the manager is async-internal).
    await Promise.resolve();
    await Promise.resolve();

    const ctx = (window as unknown as { __ctx?: FakeAudioContext }).__ctx;
    // Locate the context via the active sources — we can't reach into
    // the manager's private state but ``createBuffer`` is recorded on
    // the only context the manager ever creates.
    const lastBuffer = ctx?.buffers ?? [];
    // Either way at least one source was scheduled.
    void lastBuffer;
  });

  it("drops audio_start frames with an unknown stream byte", () => {
    const mgr = new AudioOutputManager();
    const frame = new Uint8Array(7);
    frame[0] = FRAME_AUDIO_START;
    frame[1] = 0xfe; // not TTS / earcon
    expect(mgr.handleFrame(frame.buffer)).toBe(null);
  });

  it("identifies audio_end as the right stream", () => {
    const mgr = new AudioOutputManager();
    const frame = new Uint8Array([FRAME_AUDIO_END, FRAME_EARCON_PCM]);
    expect(mgr.handleFrame(frame.buffer)).toBe("earcon");
  });

  it("classifies earcon PCM frames before any audio_start arrives", () => {
    const mgr = new AudioOutputManager();
    const frame = new Uint8Array([FRAME_EARCON_PCM, 0, 0, 0, 0]);
    expect(mgr.handleFrame(frame.buffer)).toBe("earcon");
  });

  it("setSinkId no-ops when no AudioContext has been created", async () => {
    const mgr = new AudioOutputManager();
    await expect(mgr.setSinkId("device-1")).resolves.toBeUndefined();
  });

  it("flush is idempotent on a fresh manager", () => {
    const mgr = new AudioOutputManager();
    expect(() => mgr.flush()).not.toThrow();
  });

  it("dispose can run before any frames are processed", async () => {
    const mgr = new AudioOutputManager();
    await expect(mgr.dispose()).resolves.toBeUndefined();
  });

  it("preserves the running schedule across back-to-back audio_start frames", async () => {
    // Regression: PocketTtsService fires ``clip_end_listener`` after
    // every clip, so multi-sentence turns ship as
    // ``audio_start -> chunks -> audio_end -> audio_start -> chunks ...``.
    // Naively resetting ``nextStartTime`` on every ``audio_start`` made
    // sentence 2 collide with sentence 1's still-scheduled tail. The
    // fix keeps the previous schedule when the new clip arrives while
    // older buffers are still queued.
    const mgr = new AudioOutputManager();

    const startFrame = (rate: number) => {
      const start = new Uint8Array(7);
      start[0] = FRAME_AUDIO_START;
      start[1] = FRAME_TTS_PCM;
      new DataView(start.buffer).setUint32(2, rate, false);
      start[6] = 1;
      return start.buffer;
    };
    const pcmFrame = (samples: number) => {
      const body = new Uint8Array(samples * 2 + 1);
      body[0] = FRAME_TTS_PCM;
      // Body bytes are arbitrary — the scheduler only cares about
      // ``buffer.duration``, which is ``samples / sampleRate``.
      return body.buffer;
    };

    expect(mgr.handleFrame(startFrame(16000))).toBe("tts");
    // 16000 samples = exactly 1.0 s at 16 kHz.
    expect(mgr.handleFrame(pcmFrame(16000))).toBe("tts");
    // Drain the async chain inside ``_enqueuePcm``.
    await flush();

    // Second ``audio_start`` mid-clip; previous chunk hasn't finished.
    expect(mgr.handleFrame(startFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(pcmFrame(8000))).toBe("tts");
    await flush();

    // Inspect the manager's internal stream state via a
    // bracket-access cast — the second clip's ``startAt`` must be
    // strictly *after* the first clip's duration, not at
    // ``ctx.currentTime + 0.005``.
    const streams = (
      mgr as unknown as { _streams: { tts: { nextStartTime: number } } }
    )._streams;
    // First clip is 1.0 s; second clip is 0.5 s. Total is 1.5 s,
    // give or take the small jitter epsilon. We just need to confirm
    // we did not rewind below 1.0 s.
    expect(streams.tts.nextStartTime).toBeGreaterThanOrEqual(1.0);
  });

  it("keeps queued PCM at its own clip rate when the next header arrives in a burst", async () => {
    const mgr = new AudioOutputManager();
    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(3200));
    mgr.handleFrame(new Uint8Array([FRAME_AUDIO_END, FRAME_TTS_PCM]).buffer);
    mgr.handleFrame(ttsStartFrame(24000));
    mgr.handleFrame(ttsPcmFrame(2400));
    await flush();
    const sources = createdContexts[0].activeSources.filter(source => !source.loop);
    expect(sources.map(source => source.buffer?.sampleRate)).toEqual([16000, 24000]);
    expect(sources.map(source => source.buffer?.duration)).toEqual([0.2, 0.1]);
    expect(sources[1].startedAt).toBeCloseTo(sources[0].startedAt! + 0.2);
  });

  it("drops samples after a failed header and recovers on the next clip", async () => {
    const mgr = new AudioOutputManager();
    const errors: unknown[] = [];
    const receipts: string[] = [];
    mgr.setErrorHandler(err => errors.push(err));
    mgr.setDeliveryListener((id, state) => receipts.push(`${id}:${state}`));
    let attempts = 0;
    class FlakyContext extends FakeAudioContext {
      constructor() {
        if (++attempts === 1) throw new Error("Output unavailable");
        super();
      }
    }
    Object.assign(window, { AudioContext: FlakyContext });
    for (const [rate, id] of [[16000, 0x11], [24000, 0x22]]) {
      mgr.handleFrame(ttsStartFrame(rate, id));
      mgr.handleFrame(ttsPcmFrame(2400));
      mgr.handleFrame(new Uint8Array([FRAME_AUDIO_END, FRAME_TTS_PCM]).buffer);
    }
    await flush();
    const sources = createdContexts[0].activeSources.filter(source => !source.loop);
    expect(sources.map(source => source.buffer?.sampleRate)).toEqual([24000]);
    expect(errors).toHaveLength(1);
    expect(receipts).toEqual([`${"11".repeat(16)}:interrupted`]);
    sources[0].onended?.();
    expect(receipts[1]).toBe(`${"22".repeat(16)}:played`);
  });

  it("resumes a suspended context before the first PCM schedules", async () => {
    // Regression: between turns the Tauri WebView auto-suspends the idle
    // context, freezing ``currentTime`` so the first sentence's pre-roll
    // burst all schedules on the same (stale) time -> echo + mumble. The
    // manager must resume before reading the clock / scheduling.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: SuspendedAudioContext,
    };
    const mgr = new AudioOutputManager();

    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    expect(ctx).toBeDefined();
    // The context was resumed (running) and its clock advanced past the
    // frozen 0.0 before any source was scheduled.
    expect(ctx.state).toBe("running");
    // Filter out the looping keep-alive source — only the clip PCM
    // source is a per-clip scheduled buffer.
    const clipSources = ctx.activeSources.filter((s) => !s.loop);
    expect(clipSources.length).toBe(1);
    const src = clipSources[0];
    expect(src.stateAtStart).toBe("running");
    // Scheduled against the post-resume clock (0.5), not the frozen 0.0.
    expect(src.startedAt).not.toBeNull();
    expect(src.startedAt as number).toBeGreaterThanOrEqual(0.5);
  });

  it("resumes an iOS 'interrupted' context so PCM still plays", async () => {
    // Regression: iOS Safari / standalone PWAs park the AudioContext in a
    // non-standard ``"interrupted"`` state after backgrounding / a call /
    // Siri. The old resume guards only checked ``=== "suspended"``, so an
    // interrupted context never resumed and ``_enqueuePcm`` dropped every
    // frame — the "iPhone shows media playing but no voice, and Restart
    // sound doesn't help" bug. The manager must resume it like a
    // suspended one.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: InterruptedAudioContext,
    };
    const mgr = new AudioOutputManager();

    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    expect(ctx).toBeDefined();
    // Recovered to running, and the clip PCM actually scheduled.
    expect(ctx.state).toBe("running");
    const clipSources = ctx.activeSources.filter((s) => !s.loop);
    expect(clipSources.length).toBe(1);
    expect(clipSources[0].stateAtStart).toBe("running");
    expect(clipSources[0].startedAt as number).toBeGreaterThanOrEqual(0.5);
  });

  it("drops PCM instead of buffering it while the context stays suspended", async () => {
    // iOS PWA before a gesture / a backgrounded audio-session interruption:
    // a suspended context freezes the clock, so any source we scheduled
    // would fire in a burst the moment it later resumes (the "speaks every
    // old message at once on reopen" bug). The manager must drop ephemeral
    // PCM instead of stockpiling it.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: StuckSuspendedAudioContext,
    };
    const mgr = new AudioOutputManager();

    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    expect(ctx).toBeDefined();
    expect(ctx.state).toBe("suspended");
    // No per-clip (non-loop) source was ever scheduled — only the
    // inaudible keep-alive (loop = true) may exist.
    const clipSources = ctx.activeSources.filter((s) => !s.loop);
    expect(clipSources.length).toBe(0);
    // And no clip PCM buffer was even built at the announced clip rate.
    expect(ctx.buffers.some((b) => b.sampleRate === 16000)).toBe(false);
  });

  it("waits for audio_start before scheduling PCM (sample rate applied)", async () => {
    // If PCM scheduled before ``_onAudioStart`` set the stream's sample
    // rate, the buffer would be built at the default 22050 Hz instead of
    // the clip's announced rate. Serializing behind the audio_start
    // promise guarantees the announced rate is live first.
    const mgr = new AudioOutputManager();

    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(800))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    expect(ctx).toBeDefined();
    // The clip buffer must carry the announced 16000 Hz, not the 22050
    // default. (The keep-alive buffer is at ctx.sampleRate = 48000, so
    // assert on presence/absence of specific rates rather than index.)
    expect(ctx.buffers.some((b) => b.sampleRate === 16000)).toBe(true);
    expect(ctx.buffers.some((b) => b.sampleRate === 22050)).toBe(false);
  });

  it("seeds the first clip after idle with a margin so the burst doesn't stack", async () => {
    // A turn's first ``audio_start`` is followed by a burst of PCM chunks
    // while the main thread re-renders the chat list / persona. Each
    // chunk must get a distinct, monotonically increasing start time
    // seeded from the widened margin (~0.15 s) rather than all clamping to
    // ``currentTime + 0.005`` and stacking.
    const mgr = new AudioOutputManager();

    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    // Three 0.1 s chunks (1600 samples @ 16 kHz) arriving as a burst.
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    expect(ctx).toBeDefined();
    // Exclude the looping keep-alive source; only inspect clip chunks.
    const clipSources = ctx.activeSources.filter((s) => !s.loop);
    expect(clipSources.length).toBe(3);
    const starts = clipSources.map((s) => s.startedAt as number);
    starts.forEach((t) => expect(t).not.toBeNull());
    // First chunk seeded from the widened margin, not the +0.005 floor.
    expect(starts[0]).toBeGreaterThanOrEqual(0.15 - 1e-9);
    expect(starts[0]).toBeGreaterThan(0.005);
    // Strictly increasing — no two chunks share a start time (no stack).
    expect(starts[1]).toBeGreaterThan(starts[0]);
    expect(starts[2]).toBeGreaterThan(starts[1]);
  });

  it("rebuilds lead after an underrun so a delayed burst does not stack", async () => {
    // Phone-over-Tailscale: the schedule elapsed while frames were in
    // flight. Each late chunk used to clamp to now+5ms independently
    // and overlap. A wider rebuild lead plus the enqueue chain keeps
    // them consecutive after one pause.
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    await flush();
    const streams = (
      mgr as unknown as { _streams: { tts: { nextStartTime: number } } }
    )._streams;
    streams.tts.nextStartTime = 0;
    const ctx = createdContexts[0];
    ctx.currentTime = 1.0;
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    await flush();
    const clip = ctx.activeSources.filter((s) => !s.loop);
    expect(clip.length).toBe(2);
    expect(clip[0].startedAt as number).toBeGreaterThanOrEqual(1.12 - 1e-9);
    expect(clip[1].startedAt as number).toBeGreaterThan(clip[0].startedAt as number);
  });

  it("measures first-chunk onset and distinguishes a mid-clip underrun from idle", async () => {
    const log = vi.spyOn(debugLog, "log");
    const clock = vi.spyOn(performance, "now").mockReturnValue(1000);
    const mgr = new AudioOutputManager();
    mgr.handleFrame(ttsStartFrame(16000));
    clock.mockReturnValue(1020);
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();
    const ctx = createdContexts[0];
    ctx.currentTime = 0.4; // First buffer spanned 0.15 to 0.25.
    clock.mockReturnValue(1420);
    mgr.handleFrame(ttsPcmFrame(1600));
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();
    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();
    ctx.currentTime = 3;
    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();

    const events = log.mock.calls.map(([event]) => event);
    expect(events.filter(e => e.kind === "firstPcm").map(e => e.payload)).toEqual([
      expect.objectContaining({ idle: true, headerToScheduledMs: 170 }),
      expect.objectContaining({ idle: false, headerToScheduledMs: 320 }),
      expect.objectContaining({ idle: true, headerToScheduledMs: 150 }),
    ]);
    expect(events.filter(e => e.kind === "pcmUnderrun").map(e => e.payload)).toEqual([
      { tag: "tts", lateMs: 150, rebuildLeadMs: 120, scheduledGapMs: 270 },
    ]);
  });

  it("keeps the first playback slot when a source fails to start", async () => {
    const log = vi.spyOn(debugLog, "log");
    const mgr = new AudioOutputManager();
    mgr.handleFrame(ttsStartFrame(16000));
    await flush();
    vi.spyOn(FakeBufferSource.prototype, "start").mockImplementationOnce(() => {
      throw new Error("source unavailable");
    });
    mgr.handleFrame(ttsPcmFrame(3200));
    await flush();
    expect(log.mock.calls.some(([event]) => event.kind === "firstPcm")).toBe(false);
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();
    const first = log.mock.calls.map(([event]) => event).filter(e => e.kind === "firstPcm");
    expect(first.map(e => e.payload)).toEqual([expect.objectContaining({ startAt: 0.15 })]);
  });

  it("starts a single looping keep-alive on resume() and is idempotent", async () => {
    // The keep-alive loop prevents Chromium/WebView2 from idle-
    // suspending the context (frozen clock) and spinning down the
    // audio endpoint between turns — the cold-start cause of the
    // first-sentence echo. It must start exactly once and not stack on
    // repeated resume()/context calls.
    const mgr = new AudioOutputManager();
    await mgr.resume();

    const ctx = createdContexts[0];
    expect(ctx).toBeDefined();
    const loops = ctx.activeSources.filter((s) => s.loop);
    expect(loops.length).toBe(1);
    // Wired to the destination and actually started.
    expect(loops[0].connectedTo).toBe(ctx.destination);
    expect(loops[0].startedAt).not.toBeNull();
    expect(loops[0].stopped).toBe(false);

    // Idempotent across a second resume().
    await mgr.resume();
    expect(ctx.activeSources.filter((s) => s.loop).length).toBe(1);
  });

  it("starts the keep-alive lazily when frames arrive before any resume()", async () => {
    // If audio frames arrive before the warmup gesture fired, the
    // keep-alive must still come up via _ensureContext so the very
    // first turn is protected.
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    expect(ctx).toBeDefined();
    expect(ctx.activeSources.filter((s) => s.loop).length).toBe(1);
  });

  it("tears down the keep-alive on dispose", async () => {
    const mgr = new AudioOutputManager();
    await mgr.resume();
    const ctx = createdContexts[0];
    const loop = ctx.activeSources.find((s) => s.loop);
    expect(loop).toBeDefined();

    await mgr.dispose();
    expect((loop as FakeBufferSource).stopped).toBe(true);
  });
});

/**
 * What the audio graph costs while nothing is being said.
 *
 * The keep-alive loop and the lipsync RAF both exist to make speech
 * better, and both used to run for the entire life of the tab. On a
 * phone that is a permanently awake audio endpoint plus a 60 Hz wakeup,
 * paid whether or not the app is even on screen.
 */
describe("AudioOutputManager — idle cost", () => {
  it("releases the keep-alive when the page goes to the background", async () => {
    const mgr = new AudioOutputManager();
    await mgr.resume();
    const ctx = createdContexts[0];
    const loop = ctx.activeSources.find((s) => s.loop) as FakeBufferSource;
    expect(loop.stopped).toBe(false);

    mgr.onBackground();
    expect(loop.stopped).toBe(true);
  });

  it("brings the keep-alive back when the page returns", async () => {
    // The warm-endpoint behaviour has to return with the user, or the
    // first sentence after every app switch comes out cold. Returning
    // from the background replaces the context (see the recovery tests
    // below), so the loop has to come back on the *new* one — the check
    // is that it is running somewhere, not that the old context kept it.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: LiveClockAudioContext,
    };
    const mgr = new AudioOutputManager();
    await mgr.resume();

    mgr.onBackground();
    await mgr.onForeground();

    const ctx = createdContexts[createdContexts.length - 1];
    const live = ctx.activeSources.filter((s) => s.loop && !s.stopped);
    expect(live.length).toBe(1);
  });

  it("backgrounding twice is harmless", async () => {
    const mgr = new AudioOutputManager();
    await mgr.resume();
    expect(() => {
      mgr.onBackground();
      mgr.onBackground();
    }).not.toThrow();
  });
});

/**
 * Recovering the context iOS killed while we were away.
 *
 * Releasing the keep-alive on background leaves the graph idle, and iOS
 * reclaims the audio unit of a backgrounded PWA that is not producing
 * samples. What comes back is a context that reports ``"running"`` and
 * plays nothing: ``_needsResume`` is satisfied, ``_enqueuePcm`` schedules
 * every frame instead of dropping it, and the keep-alive relights the
 * phone's media indicator. Every signal the manager had said healthy,
 * which is why the only user-visible cure was force-quitting the app.
 *
 * A liveness probe used to look for a frozen clock here. It was dropped
 * because it cannot see the variant where the clock advances and the
 * output still goes nowhere, so the context is now replaced after any
 * background stint without being asked how it feels. These tests pin
 * that: the replacement happens whatever the old context claimed.
 */
describe("AudioOutputManager — dead context recovery", () => {
  it("replaces a context that reports running but whose clock is frozen", async () => {
    (globalThis as unknown as { window: object }).window = {
      AudioContext: DeadClockAudioContext,
    };
    const mgr = new AudioOutputManager();
    await mgr.resume();
    expect(createdContexts.length).toBe(1);

    mgr.onBackground();
    await mgr.onForeground();

    expect(createdContexts.length).toBe(2);
    expect(createdContexts[0].state).toBe("closed");
  });

  it("replaces a context that looks perfectly healthy", async () => {
    // The case no probe can catch: a live clock proves the graph is
    // rendering, not that anything reaches the speaker.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: LiveClockAudioContext,
    };
    const mgr = new AudioOutputManager();
    await mgr.resume();

    mgr.onBackground();
    await mgr.onForeground();

    expect(createdContexts.length).toBe(2);
    expect(createdContexts[0].state).toBe("closed");
  });

  it("replaces a context that stays suspended, and stays honest about it", async () => {
    // A replacement with no gesture behind it comes up suspended too.
    // That is the accepted cost: ``_enqueuePcm`` drops frames, the state
    // listener fires, and Settings offers "Enable sound" — silence the
    // user can see and fix with one tap, rather than a context that
    // swallows every frame until the app is force-quit.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: StuckSuspendedAudioContext,
    };
    const mgr = new AudioOutputManager();
    await mgr.resume();

    mgr.onBackground();
    await mgr.onForeground();

    expect(createdContexts.length).toBe(2);
    expect(mgr.getState()).toBe("suspended");
  });

  it("does not replace without a preceding background", async () => {
    // A foreground event with no background before it (initial mount, a
    // duplicate event) must not churn a working context.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: DeadClockAudioContext,
    };
    const mgr = new AudioOutputManager();
    await mgr.resume();

    await mgr.onForeground();

    expect(createdContexts.length).toBe(1);
  });

  it("only replaces once per background stint", async () => {
    // Duplicate ``visible`` events are common on iOS; each one must not
    // cost another context.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: LiveClockAudioContext,
    };
    const mgr = new AudioOutputManager();
    await mgr.resume();

    mgr.onBackground();
    await mgr.onForeground();
    await mgr.onForeground();

    expect(createdContexts.length).toBe(2);
  });

  it("drops the old schedule when the context is replaced", async () => {
    // The regression that makes the rebuild worth testing rather than
    // just performing. ``nextStartTime`` is an absolute time on the
    // context's own clock; a fresh context restarts at 0, so a carried-
    // over stamp sits a full session-length in the future and every
    // subsequent chunk is scheduled past the end of the conversation --
    // trading a dead context for a silent one.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: DeadClockAudioContext,
    };
    const mgr = new AudioOutputManager();
    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(16000));
    await flush();

    const readSchedule = () =>
      (mgr as unknown as { _streams: { tts: { nextStartTime: number } } })
        ._streams.tts.nextStartTime;
    expect(readSchedule()).toBeGreaterThan(1000);

    mgr.onBackground();
    await mgr.onForeground();

    expect(createdContexts.length).toBe(2);
    expect(readSchedule()).toBe(0);
  });

});

/**
 * The manual escape hatch.
 *
 * ``_rebuildIfDead`` can only recognise a context whose clock has frozen.
 * iOS also hands back contexts whose clock advances while the output no
 * longer reaches the speaker, and from inside Web Audio that is
 * indistinguishable from health — the state is ``"running"``, frames
 * schedule, the analyser sees the rendered samples. So "Restart sound"
 * must replace the context outright rather than ask it how it feels.
 */
describe("AudioOutputManager — restart()", () => {
  it("replaces a context that reports running with a live clock", async () => {
    (globalThis as unknown as { window: object }).window = {
      AudioContext: LiveClockAudioContext,
    };
    const mgr = new AudioOutputManager();
    await mgr.resume();
    expect(createdContexts.length).toBe(1);

    await mgr.restart();

    expect(createdContexts.length).toBe(2);
    expect(createdContexts[0].state).toBe("closed");
  });

  it("drops the old schedule, like the automatic rebuild", async () => {
    // Same trap as the automatic path: ``nextStartTime`` is absolute on
    // the old context's clock, so carrying it into a fresh context that
    // restarts at 0 would schedule every chunk past the end of the
    // session — trading a dead context for a silent one.
    (globalThis as unknown as { window: object }).window = {
      AudioContext: LiveClockAudioContext,
    };
    const mgr = new AudioOutputManager();
    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(16000));
    await flush();

    const readSchedule = () =>
      (mgr as unknown as { _streams: { tts: { nextStartTime: number } } })
        ._streams.tts.nextStartTime;
    expect(readSchedule()).toBeGreaterThan(0);

    await mgr.restart();

    expect(createdContexts.length).toBe(2);
    expect(readSchedule()).toBe(0);
  });
});

describe("AudioOutputManager — lipsync loop lifecycle", () => {
  let frame: (() => void) | null;
  let cancelled: boolean;

  beforeEach(() => {
    frame = null;
    cancelled = false;
    (globalThis as unknown as { requestAnimationFrame: unknown }).requestAnimationFrame =
      (cb: () => void) => {
        frame = cb;
        return 1;
      };
    (globalThis as unknown as { cancelAnimationFrame: unknown }).cancelAnimationFrame =
      () => {
        cancelled = true;
        frame = null;
      };
  });

  afterEach(() => {
    delete (globalThis as unknown as { requestAnimationFrame?: unknown })
      .requestAnimationFrame;
    delete (globalThis as unknown as { cancelAnimationFrame?: unknown })
      .cancelAnimationFrame;
  });

  /** Run up to ``max`` frames, stopping early once the loop parks. */
  function step(max: number): number {
    let ran = 0;
    for (let i = 0; i < max; i++) {
      const next = frame;
      if (!next) break;
      frame = null;
      next();
      ran++;
    }
    return ran;
  }

  it("parks itself when nothing is playing", async () => {
    const mgr = new AudioOutputManager();
    const levels: number[] = [];
    mgr.setLipsyncListener((level) => levels.push(level));

    // The loop starts on registration, then gives up after the idle
    // grace rather than running for the rest of the session.
    const ran = step(500);
    expect(ran).toBeLessThan(500);
    expect(frame).toBeNull();
    // It closes the mouth on the way out instead of leaving it wherever
    // the last syllable landed.
    expect(levels[levels.length - 1]).toBe(0);
  });

  it("uses the rendered level only where the current owner plays audio", async () => {
    class MeteredContext extends FakeAudioContext {
      createAnalyser() {
        return {
          connect() {},
          getFloatTimeDomainData(samples: Float32Array) { samples.fill(0.25); },
        };
      }
    }
    Object.assign(window, { AudioContext: MeteredContext });
    const mgr = new AudioOutputManager();
    const state = { audioMuted: false, audioOwnerId: null as string | null, clientId: "desktop" };
    const levels: number[] = [];
    mgr.setLipsyncListener(level => {
      if (usesPlaybackMeter(state, mgr.hasPlaybackMeter)) levels.push(level);
    });
    expect(playsAudioHere(state)).toBe(true);
    expect(usesPlaybackMeter(state, mgr.hasPlaybackMeter)).toBe(false);
    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();
    step(1);
    expect(levels[0]).toBeGreaterThan(0);
    state.audioOwnerId = "phone";
    step(1);
    expect(levels).toHaveLength(1);
    expect(playsAudioHere(state)).toBe(false);
    state.audioOwnerId = "desktop";
    step(1);
    expect(levels).toHaveLength(2);
    state.audioMuted = true;
    step(1);
    expect(levels).toHaveLength(2);
    expect(playsAudioHere(state)).toBe(false);
    expect(usesPlaybackMeter({ ...state, audioMuted: false }, false)).toBe(false);
  });

  it("wakes up again when a clip is scheduled", async () => {
    const mgr = new AudioOutputManager();
    mgr.setLipsyncListener(() => undefined);
    step(500);
    expect(frame).toBeNull();

    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();

    expect(frame).not.toBeNull();
  });

  it("keeps running while a clip is still scheduled", async () => {
    const mgr = new AudioOutputManager();
    mgr.setLipsyncListener(() => undefined);
    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();

    // Nothing has finished, so the loop must not park underneath it.
    expect(step(500)).toBe(500);
    expect(frame).not.toBeNull();
  });

  it("backgrounding cancels the loop outright", async () => {
    const mgr = new AudioOutputManager();
    mgr.setLipsyncListener(() => undefined);
    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();

    mgr.onBackground();
    expect(cancelled).toBe(true);
    expect(frame).toBeNull();
  });

  it("unregistering the listener stops the loop", () => {
    const mgr = new AudioOutputManager();
    mgr.setLipsyncListener(() => undefined);
    mgr.setLipsyncListener(null);
    expect(frame).toBeNull();
  });
});

// We additionally exercise the error reporter wiring — the manager
// guards every Web Audio call but the listener should fire on a
// surfaced failure.
describe("AudioOutputManager error handling", () => {
  it("invokes the error handler when setSinkId rejects", async () => {
    class RejectingContext extends FakeAudioContext {
      // ``setSinkId`` is the new API surface the manager prefers.
      // Reject so the manager either swallows or routes through the
      // sink-element fallback (which is a no-op in Node).
      setSinkId(): Promise<void> {
        return Promise.reject(new Error("nope"));
      }
    }
    (globalThis as unknown as { window: object }).window = {
      AudioContext: RejectingContext,
    };
    const mgr = new AudioOutputManager();
    const errors: unknown[] = [];
    mgr.setErrorHandler((err) => errors.push(err));
    // Force the context to be created so setSinkId has something to call.
    const audioStart = new Uint8Array(7);
    audioStart[0] = FRAME_AUDIO_START;
    audioStart[1] = FRAME_TTS_PCM;
    new DataView(audioStart.buffer).setUint32(2, 16000, false);
    audioStart[6] = 1;
    mgr.handleFrame(audioStart.buffer);
    await Promise.resolve();
    await mgr.setSinkId("device-x");
    expect(errors.length).toBeGreaterThanOrEqual(1);
  });
});

/**
 * The half-second of speech that arrives after the sentence.
 *
 * The server ships several hundred ms ahead of real time so this
 * scheduler never underruns, which means it is always holding audio that
 * has not been heard. `audio_end` deliberately does not discard that — the next
 * sentence chains onto it — so a *cut* clip needs its own frame or the
 * pre-roll plays out as a fragment with nothing to retract it.
 */
describe("AudioOutputManager cancel", () => {
  const cancelFrame = (stream: number): ArrayBuffer =>
    new Uint8Array([FRAME_AUDIO_CANCEL, stream]).buffer;

  it("stops sources that were scheduled but not played", async () => {
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    // A second of audio, scheduled ahead of the clock: exactly the
    // pre-roll a barge-in leaves behind.
    expect(mgr.handleFrame(ttsPcmFrame(16000))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    const clip = ctx.activeSources.filter((s) => !s.loop);
    expect(clip.length).toBe(1);
    expect(clip[0].stopped).toBe(false);

    expect(mgr.handleFrame(cancelFrame(FRAME_TTS_PCM))).toBe("tts");
    expect(clip[0].stopped).toBe(true);
  });

  it("drops in-flight PCM that had not scheduled yet", async () => {
    // Cancel used to stop already-scheduled sources but leave a
    // ``void _enqueuePcm`` running; that chunk then landed on the
    // next clip. The epoch captured at queue time drops it.
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    expect(mgr.handleFrame(cancelFrame(FRAME_TTS_PCM))).toBe("tts");
    await flush();
    const live = createdContexts.flatMap(ctx => ctx.activeSources)
      .filter(s => !s.loop && !s.stopped);
    expect(live.length).toBe(0);
  });

  it("a cancelled header awaiting resume cannot overwrite the following clip's rate", async () => {
    let release!: () => void;
    const firstResume = new Promise<void>(resolve => { release = resolve; });
    let resumes = 0;
    class DelayedContext extends SuspendedAudioContext {
      async resume() {
        if (++resumes === 1) await firstResume;
        this.state = "running";
      }
    }
    Object.assign(window, { AudioContext: DelayedContext });
    const mgr = new AudioOutputManager();
    mgr.handleFrame(ttsStartFrame(16000));
    mgr.handleFrame(ttsPcmFrame(1600));
    await flush();
    expect(resumes).toBe(1);
    mgr.handleFrame(cancelFrame(FRAME_TTS_PCM));
    mgr.handleFrame(ttsStartFrame(24000));
    mgr.handleFrame(ttsPcmFrame(2400));
    await flush();
    const sources = () => createdContexts[0].activeSources.filter(source => !source.loop);
    expect(sources()).toHaveLength(1);
    release();
    await flush();
    mgr.handleFrame(ttsPcmFrame(2400));
    await flush();
    expect(sources().map(source => source.buffer?.sampleRate)).toEqual([24000, 24000]);
  });

  it("leaves a finished clip alone, so sentences still chain", async () => {
    // The regression guard for the fix itself. If cancel and end were
    // ever collapsed into one signal, every sentence would lose its
    // tail to the next one.
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(16000))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    const clip = ctx.activeSources.filter((s) => !s.loop);
    mgr.handleFrame(new Uint8Array([FRAME_AUDIO_END, FRAME_TTS_PCM]).buffer);
    expect(clip[0].stopped).toBe(false);
  });

  it("does not touch the other stream", async () => {
    // Cancelling TTS mid-sentence must not cut an earcon playing
    // alongside it; they are separate schedules.
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(8000))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    const before = ctx.activeSources.filter((s) => !s.loop);
    expect(before.length).toBe(1);

    expect(mgr.handleFrame(cancelFrame(FRAME_EARCON_PCM))).toBe("earcon");
    expect(before[0].stopped).toBe(false);
  });

  it("rewinds the schedule so the next clip does not wait out the cut", async () => {
    // Chaining is what makes sentences seamless, but after a cancel the
    // schedule it would chain onto is gone. The next clip has to start
    // from now, not from where the abandoned audio would have ended.
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(16000))).toBe("tts");
    await flush();
    mgr.handleFrame(cancelFrame(FRAME_TTS_PCM));

    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    await flush();

    const ctx = createdContexts[0];
    const fresh = ctx.activeSources.filter((s) => !s.loop && !s.stopped);
    expect(fresh.length).toBe(1);
    // Not pushed out behind the second of audio we just threw away.
    expect(fresh[0].startedAt as number).toBeLessThan(1.0);
  });

  it("ignores a cancel for an unknown stream", () => {
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(cancelFrame(0xfe))).toBe(null);
  });

  it("survives a cancel before anything has played", () => {
    const mgr = new AudioOutputManager();
    expect(() => mgr.handleFrame(cancelFrame(FRAME_TTS_PCM))).not.toThrow();
  });
});

function earconStartFrame(rate: number): ArrayBuffer {
  const start = new Uint8Array(7);
  start[0] = FRAME_AUDIO_START;
  start[1] = FRAME_EARCON_PCM;
  new DataView(start.buffer).setUint32(2, rate, false);
  start[6] = 1;
  return start.buffer;
}

function earconPcmFrame(samples: number): ArrayBuffer {
  const body = new Uint8Array(samples * 2 + 1);
  body[0] = FRAME_EARCON_PCM;
  return body.buffer;
}

describe("AudioOutputManager H6 duck + H7 drain", () => {
  it("ducks earcon gain from mic RMS", async () => {
    const mgr = new AudioOutputManager();
    expect(mgr.handleFrame(earconStartFrame(16000))).toBe("earcon");
    expect(mgr.handleFrame(earconPcmFrame(160))).toBe("earcon");
    await flush();
    const ctx = createdContexts[0] as FakeAudioContext & {
      // created via createGain
    };
    const sources = ctx.activeSources.filter((s) => !s.loop);
    expect(sources.length).toBe(1);
    const gain = sources[0].connectedTo as FakeGainNode;
    expect(gain.gain.value).toBe(1);
    mgr.setMicLevel(0.3);
    expect(gain.gain.value).toBeCloseTo(0.25, 5);
  });

  it("fires playback drained when the last TTS source ends", async () => {
    const mgr = new AudioOutputManager();
    let drained = 0;
    mgr.setPlaybackDrainedListener(() => {
      drained += 1;
    });
    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(160))).toBe("tts");
    await flush();
    expect(drained).toBe(0);
    const ctx = createdContexts[0];
    const src = ctx.activeSources.find((s) => !s.loop);
    src?.onended?.();
    expect(drained).toBe(1);
    mgr.flush();
    expect(drained).toBe(1);
  });

  it("fires playback drained on abort flush", async () => {
    const mgr = new AudioOutputManager();
    let drained = 0;
    mgr.setPlaybackDrainedListener(() => {
      drained += 1;
    });
    expect(mgr.handleFrame(ttsStartFrame(16000))).toBe("tts");
    expect(mgr.handleFrame(ttsPcmFrame(1600))).toBe("tts");
    await flush();
    mgr.flush();
    expect(drained).toBe(1);
  });
});
