import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  currentCue,
  DubSyncEngine,
  type Cue,
  type SyncSettings,
} from "./DubSyncEngine";

function cue(id: number, start: number, end: number): Cue {
  return {
    id,
    start,
    end,
    duration: end - start,
    text: "Hello",
    translated_text: "Cześć",
    url: String(id),
  };
}

const cues = [cue(1, 0.35, 3.35), cue(2, 5, 8), cue(3, 10, 12)];
const defaults: SyncSettings = {
  offset: 0,
  originalVolume: 25,
  dubVolume: 100,
  ducking: false,
};

it("uses half-open time ranges and the newest active caption on overlaps", () => {
  expect(currentCue([], 0)).toBeNull();
  expect(currentCue(cues, -1)).toBeNull();
  expect(currentCue(cues, 0.35)).toBe(cues[0]);
  expect(currentCue(cues, 3.35)).toBeNull();
  expect(currentCue(cues, 6)).toBe(cues[1]);
  expect(currentCue(cues, 13)).toBeNull();
  const overlap = [cue(1, 0, 3), cue(2, 1, 2)];
  expect(currentCue(overlap, 1.5)).toBe(overlap[1]);
  expect(currentCue(overlap, 2)).toBe(overlap[0]);
});

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(0);
});
afterEach(() => vi.useRealTimers());

const clock = () => Date.now() / 1000;
const advance = (ms: number) => vi.advanceTimersByTime(ms);

function fakeSource() {
  return {
    buffer: null as AudioBuffer | null,
    playbackRate: { value: 1 },
    connect: vi.fn(),
    disconnect: vi.fn(),
    start: vi.fn<(when: number, offset: number) => void>(),
    stop: vi.fn(),
    onended: null as (() => void) | null,
  };
}

function setup(
  settings = defaults,
  items = cues,
  duration = 12,
  decoded: Record<number, number> = {},
) {
  let state = 2;
  let rate = 1;
  let position = 0;
  let anchor = clock();
  const player = {
    getDuration: () => duration,
    getCurrentTime: () =>
      position + (state === 1 ? (clock() - anchor) * rate : 0),
    getPlayerState: () => state,
    getPlaybackRate: () => rate,
    setVolume: vi.fn(),
  };
  const sources: ReturnType<typeof fakeSource>[] = [];
  const gain = {
    gain: { value: 1, setTargetAtTime: vi.fn() },
    connect: vi.fn(),
    disconnect: vi.fn(),
  };
  const audio = {
    get currentTime() {
      return clock();
    },
    destination: {},
    createGain: () => gain,
    createBufferSource: () => {
      const source = fakeSource();
      sources.push(source);
      return source;
    },
  };
  const buffers = new Map(
    items.map((item) => [
      item.id,
      { duration: decoded[item.id] ?? item.duration } as AudioBuffer,
    ]),
  );
  const caption = vi.fn();
  const engine = new DubSyncEngine(
    player,
    audio as unknown as AudioContext,
    items,
    buffers,
    settings,
    caption,
  );
  function seek(t: number) {
    anchor = clock();
    position = t;
  }
  function changeState(next: number) {
    seek(player.getCurrentTime());
    state = next;
    engine.setState(state);
  }
  function speed(next: number) {
    seek(player.getCurrentTime());
    rate = next;
  }
  function assertSynced(item: Cue, actionTime: number) {
    const source = sources.at(-1)!;
    expect(source.buffer).toBe(buffers.get(item.id));
    const [when, offset] = source.start.mock.calls[0];
    expect(when - actionTime).toBeGreaterThanOrEqual(0);
    expect(when - actionTime).toBeLessThan(0.15);
    const spokenTime =
      item.start + offset + (clock() - when) * source.playbackRate.value;
    expect(Math.abs(spokenTime - player.getCurrentTime())).toBeLessThan(0.001);
  }
  return {
    engine,
    player,
    gain,
    sources,
    caption,
    seek,
    changeState,
    speed,
    assertSynced,
  };
}

it("plans a precise future start, cancels it on pause and never plays the same cue twice", () => {
  const { engine, player, sources, changeState } = setup();
  expect(player.setVolume).toHaveBeenLastCalledWith(25);
  changeState(1);
  advance(161);
  expect(sources[0].start).toHaveBeenCalledWith(0.35, 0);
  changeState(2);
  expect(sources[0].stop).toHaveBeenCalledOnce();
  advance(700);
  changeState(1);
  expect(sources[1].start.mock.calls[0][0]).toBeCloseTo(1.05);
  advance(1000);
  expect(sources).toHaveLength(2);
  sources[1].onended?.();
  expect(sources[1].disconnect).toHaveBeenCalledOnce();
  engine.destroy();
  expect(sources[1].stop).not.toHaveBeenCalled();
});

it("resumes inside a line after pause and buffering, then tracks both seek directions within 150 ms", () => {
  const { engine, sources, caption, seek, changeState, assertSynced } = setup();
  changeState(1);
  advance(913);
  for (const state of [2, 3]) {
    changeState(state);
    expect(sources.at(-1)!.stop).toHaveBeenCalledOnce();
    advance(410);
    changeState(1);
    assertSynced(cues[0], clock());
    advance(100);
  }
  for (const [t, cue] of [
    [5.6, cues[1]],
    [1.1, cues[0]],
  ] as const) {
    const old = sources.at(-1)!;
    const actionTime = clock();
    seek(t);
    advance(80);
    expect(old.stop).toHaveBeenCalledOnce();
    expect(caption.mock.lastCall?.[0]).toBe(cue);
    assertSynced(cue, actionTime);
  }
  changeState(0);
  expect(sources.at(-1)!.stop).toHaveBeenCalledOnce();
  engine.destroy();
});

it("lets a short last word finish at the natural end, but cuts it on pause", () => {
  const { engine, sources, seek, changeState } = setup();
  seek(11.5);
  changeState(1);
  advance(110);
  changeState(0);
  advance(400);
  expect(sources.at(-1)!.stop).not.toHaveBeenCalled();
  sources.at(-1)!.onended?.();
  seek(11.5);
  changeState(1);
  expect(sources).toHaveLength(2);
  advance(100);
  changeState(2);
  expect(sources.at(-1)!.stop).toHaveBeenCalledOnce();
  engine.destroy();
});

it("follows a small seek in either direction without a player state event", () => {
  const { engine, sources, player, seek, changeState, assertSynced } = setup();
  changeState(1);
  advance(1200);
  for (const jump of [-0.24, 0.2]) {
    const old = sources.at(-1)!;
    const actionTime = clock();
    seek(player.getCurrentTime() + jump);
    advance(80);
    expect(old.stop).toHaveBeenCalledOnce();
    assertSynced(cues[0], actionTime);
  }
  engine.destroy();
});

it.each([160, 240])(
  "withdraws a queued start when PLAYING freezes at %i ms",
  (freezeMs) => {
    const { engine, sources, player, seek, changeState, caption } = setup();
    changeState(1);
    advance(freezeMs);
    expect(sources[0].start).toHaveBeenCalledWith(0.35, 0);
    const read = player.getCurrentTime;
    const frozen = read();
    player.getCurrentTime = () => frozen;
    advance(320 - freezeMs);
    expect(sources[0].stop).toHaveBeenCalledOnce();
    expect(sources[0].disconnect).toHaveBeenCalledOnce();
    advance(800);
    expect(sources).toHaveLength(1);
    expect(caption.mock.lastCall?.[0]).toBeNull();
    seek(frozen);
    player.getCurrentTime = read;
    const expected = clock() + cues[0].start - frozen;
    advance(240);
    expect(sources[1].start.mock.calls[0][0]).toBeCloseTo(expected);
    expect(sources[1].start.mock.calls[0][1]).toBe(0);
    expect(caption.mock.lastCall?.[0]).toBe(cues[0]);
    engine.destroy();
  },
);

it("resumes a stalled voice at its exact stopped sample once the film catches up", () => {
  const { engine, sources, player, seek, changeState, caption } = setup();
  changeState(1);
  advance(640);
  const read = player.getCurrentTime;
  player.getCurrentTime = () => 0.64;
  advance(320);
  expect(sources[0].stop).toHaveBeenCalledOnce();
  const heard = clock() - cues[0].start;
  advance(800);
  expect(sources).toHaveLength(1);
  seek(0.64);
  player.getCurrentTime = read;
  const resume = clock() + 0.32;
  advance(240);
  expect(caption.mock.lastCall?.[0]).toBeNull();
  advance(160);
  const [when, offset] = sources[1].start.mock.calls[0];
  expect(when).toBeCloseTo(resume);
  expect(offset).toBeCloseTo(heard);
  expect(caption.mock.lastCall?.[1]).toBeCloseTo(player.getCurrentTime());
  engine.destroy();
});

it("honors a forward seek during a longer stall instead of replaying the held cue", () => {
  const { engine, sources, player, seek, changeState, assertSynced } = setup();
  changeState(1);
  advance(640);
  const read = player.getCurrentTime;
  player.getCurrentTime = () => 0.64;
  advance(6000);
  expect(sources[0].stop).toHaveBeenCalledOnce();
  seek(5.2);
  player.getCurrentTime = read;
  const actionTime = clock();
  advance(80);
  assertSynced(cues[1], actionTime);
  expect(sources).toHaveLength(2);
  engine.destroy();
});

it.each([0.1, 0.25])(
  "does not interrupt speech for a clock sampled every %s seconds",
  (step) => {
    const { engine, sources, player, changeState } = setup(defaults, [
      cue(1, 0, 9),
    ]);
    const read = player.getCurrentTime;
    player.getCurrentTime = () => Math.floor(read() / step) * step;
    changeState(1);
    advance(7500);
    expect(sources).toHaveLength(1);
    expect(sources[0].stop).not.toHaveBeenCalled();
    engine.destroy();
  },
);

it("corrects a gradual lead on a moving clock without skipping or repeating speech", () => {
  const { engine, sources, player, changeState } = setup(defaults, [
    cue(1, 0, 9),
  ]);
  const read = player.getCurrentTime;
  player.getCurrentTime = () => read() * 0.9;
  changeState(1);
  advance(1280);
  expect(sources[0].stop).toHaveBeenCalledOnce();
  const [when, offset] = sources[1].start.mock.calls[0];
  expect(offset).toBeCloseTo(1.28);
  expect(when - clock()).toBeCloseTo(offset - player.getCurrentTime());
  engine.destroy();
});

it("plays every remaining line to completion beyond a frozen video clock", () => {
  const items = [cue(1, 0, 4), cue(2, 4, 6), cue(3, 6, 8.5)];
  const { engine, sources, caption, changeState } = setup(defaults, items, 1.5);
  changeState(1);
  advance(1500);
  changeState(0);
  advance(3000);
  expect(sources[0].stop).not.toHaveBeenCalled();
  expect(sources[1].start).toHaveBeenCalledWith(4, 0);
  expect(caption.mock.lastCall?.[0]).toBe(items[1]);
  expect(caption.mock.lastCall?.[1]).toBeCloseTo(4.48);
  advance(3000);
  expect(sources[2].start).toHaveBeenCalledWith(6, 0);
  expect(caption.mock.lastCall?.[0]).toBe(items[2]);
  advance(2000);
  expect(caption.mock.lastCall?.[0]).toBeNull();
  expect(sources).toHaveLength(3);
  engine.destroy();
});

it.each([2, 3, 5, -1])(
  "stops a scheduled tail immediately on state %s",
  (state) => {
    const { engine, sources, changeState } = setup(
      defaults,
      [cue(1, 0, 4), cue(2, 4, 6)],
      2,
    );
    changeState(1);
    advance(2000);
    changeState(0);
    expect(sources).toHaveLength(2);
    changeState(state);
    expect(sources.every((source) => source.stop.mock.calls.length === 1)).toBe(
      true,
    );
    advance(8000);
    expect(sources).toHaveLength(2);
    engine.destroy();
  },
);

it("cancels the tail on seek, restarts cleanly and releases queued sources", () => {
  const { engine, sources, seek, changeState } = setup(
    defaults,
    [cue(1, 0, 6)],
    2,
  );
  changeState(1);
  advance(2000);
  changeState(0);
  seek(0);
  advance(80);
  expect(sources[0].stop).toHaveBeenCalledOnce();
  changeState(1);
  expect(sources[1].start).toHaveBeenCalledWith(clock(), 0);
  advance(2000);
  changeState(0);
  engine.destroy();
  expect(sources[1].stop).toHaveBeenCalledOnce();
  expect(vi.getTimerCount()).toBe(0);
});

it("does not interpret a seek to the final frame as a natural end", () => {
  const { engine, sources, seek, changeState } = setup(
    defaults,
    [cue(1, 0, 6), cue(2, 6, 9)],
    5,
  );
  changeState(1);
  advance(1000);
  seek(5);
  changeState(0);
  expect(sources).toHaveLength(1);
  expect(sources[0].stop).toHaveBeenCalledOnce();
  engine.destroy();
});

it("keeps a short phrase that fell between throttled polls and finishes after a late end signal", () => {
  const { engine, sources, changeState, seek } = setup(
    defaults,
    [cue(1, 0.3, 0.6), cue(2, 0.6, 3.2)],
    1,
  );
  changeState(1);
  // Shift only the simulated clocks, without running any interval callbacks.
  vi.setSystemTime(780);
  engine.setState(1);
  expect(sources[0].start).toHaveBeenCalledWith(0.78, 0);
  expect(sources[1].start).toHaveBeenCalledWith(1.08, 0);
  vi.setSystemTime(1950);
  seek(1);
  changeState(0);
  expect(sources[1].stop).not.toHaveBeenCalled();
  engine.destroy();
});

it("preserves delayed speech and rate when the last line starts after the film", () => {
  const { engine, sources, caption, speed, changeState } = setup(
    { ...defaults, offset: -1 },
    [cue(1, 1.8, 5)],
    2,
  );
  speed(2);
  changeState(1);
  advance(1000);
  changeState(0);
  expect(sources[0].start).toHaveBeenCalledWith(1.4, 0);
  expect(sources[0].playbackRate.value).toBe(2);
  advance(1000);
  expect(caption.mock.lastCall?.[1]).toBeCloseTo(3);
  engine.destroy();
});

it("keeps all decoded speech in an older overlapping project and recovers in silence", () => {
  const items = [cue(1, 0, 1.9), cue(2, 1.8, 3), cue(3, 6, 8)];
  const { engine, sources, caption, changeState } = setup(defaults, items, 8, {
    1: 2.08,
  });
  changeState(1);
  advance(2020);
  expect(caption.mock.lastCall?.[0].id).toBe(1);
  advance(4000);
  expect(sources[1].start).toHaveBeenCalledWith(2.08, 0);
  expect(sources[2].start).toHaveBeenCalledWith(6, 0);
  expect(items[1].start).toBe(1.8);
  engine.destroy();
});

it("handles playback speed and offsets without restarting sources on volume changes", () => {
  const { engine, player, sources, gain, changeState, speed, assertSynced } =
    setup();
  changeState(1);
  advance(731);
  speed(2);
  advance(80);
  expect(sources[0].stop).toHaveBeenCalledOnce();
  expect(sources[1].playbackRate.value).toBe(2);
  assertSynced(cues[0], 0.731);
  engine.update({ ...defaults, originalVolume: 40, dubVolume: 60 });
  expect(gain.gain.setTargetAtTime).toHaveBeenCalledWith(0.6, clock(), 0.015);
  expect(player.setVolume).toHaveBeenLastCalledWith(40);
  expect(sources).toHaveLength(2);
  engine.update({ ...defaults, offset: 0.5 });
  expect(sources[1].stop).toHaveBeenCalledOnce();
  expect(sources[2].start.mock.calls[0][1]).toBeCloseTo(
    player.getCurrentTime() + 0.5 - 0.35,
  );
  engine.update({ ...defaults, offset: -1 });
  expect(sources[3].start.mock.calls[0][0]).toBeCloseTo(
    clock() + (1.35 - player.getCurrentTime()) / 2,
  );
  engine.destroy();
});

it("ducks gradually during speech and restores volume and releases timers on teardown", () => {
  const { engine, player, sources, gain, changeState } = setup({
    ...defaults,
    ducking: true,
  });
  changeState(1);
  expect(player.setVolume).toHaveBeenLastCalledWith(80);
  advance(410);
  expect(player.setVolume.mock.lastCall?.[0]).toBeGreaterThan(25);
  expect(player.setVolume.mock.lastCall?.[0]).toBeLessThan(80);
  advance(240);
  expect(player.setVolume).toHaveBeenLastCalledWith(25);
  advance(3100);
  expect(player.setVolume).toHaveBeenLastCalledWith(80);
  engine.destroy();
  engine.destroy();
  expect(vi.getTimerCount()).toBe(0);
  expect(gain.disconnect).toHaveBeenCalledOnce();
  expect(sources[0].stop).toHaveBeenCalledOnce();
  expect(player.setVolume).toHaveBeenLastCalledWith(100);
});
