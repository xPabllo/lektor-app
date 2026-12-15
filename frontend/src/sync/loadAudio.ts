import type { Cue } from "./DubSyncEngine";

export async function decodeCues(
  context: AudioContext,
  items: Cue[],
  signal: AbortSignal,
  progress: (value: number) => void,
) {
  const buffers = new Map<number, AudioBuffer>();
  let cursor = 0;
  async function worker() {
    while (cursor < items.length && !signal.aborted) {
      const item = items[cursor++];
      const res = await fetch(item.url, { signal, cache: "no-store" });
      if (!res.ok)
        throw Error(
          "Brak nagrania segmentu " + item.id + ". Wygeneruj lektora ponownie.",
        );
      const buffer = await context.decodeAudioData(await res.arrayBuffer());
      if (signal.aborted) return;
      buffers.set(item.id, buffer);
      progress(Math.round((buffers.size / items.length) * 100));
    }
  }
  await Promise.all(Array.from({ length: Math.min(items.length, 4) }, worker));
  return buffers;
}

export function savedOffset(id: string): number {
  try {
    const value = Number(localStorage.getItem("lektor-offset-" + id));
    if (Number.isFinite(value) && Math.abs(value) <= 10) return value;
  } catch {
    /* Storage can be restricted in private mode. */
  }
  return 0;
}

export function saveOffset(id: string, value: number) {
  try {
    localStorage.setItem("lektor-offset-" + id, String(value));
  } catch {
    /* Keep the active setting in memory. */
  }
}
