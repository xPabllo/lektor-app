import { afterEach, expect, it, vi } from "vitest";
import { decodeCues, savedOffset, saveOffset } from "./loadAudio";
import type { Cue } from "./DubSyncEngine";

afterEach(() => vi.unstubAllGlobals());

it("isolates film settings and tolerates disabled storage", () => {
  const data = new Map();
  vi.stubGlobal("localStorage", {
    setItem: data.set.bind(data),
    getItem: data.get.bind(data),
  });
  saveOffset("film", 1.3);
  expect(savedOffset("film")).toBe(1.3);
  expect(savedOffset("another")).toBe(0);
  vi.stubGlobal("localStorage", {
    getItem: () => {
      throw new Error();
    },
    setItem: () => {
      throw new Error();
    },
  });
  expect(savedOffset("film")).toBe(0);
  expect(() => saveOffset("film", 5)).not.toThrow();
});

it("decodes the complete manifest and reports progress", async () => {
  const context = {
    decodeAudioData: vi.fn(async () => ({ duration: 2 })),
  } as unknown as AudioContext;
  const cues = Array.from(
    { length: 10 },
    (_, i) => ({ id: i, url: "/audio/" + i }) as Cue,
  );
  vi.stubGlobal("fetch", async () => new Response(new ArrayBuffer(16)));
  const progress = vi.fn();
  const buffers = await decodeCues(
    context,
    cues,
    new AbortController().signal,
    progress,
  );
  expect(buffers.size).toBe(10);
  expect(progress).toHaveBeenLastCalledWith(100);
  expect(buffers.get(2)?.duration).toBe(2);
});
