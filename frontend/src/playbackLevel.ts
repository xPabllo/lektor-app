import { createContext, type RefObject } from "react";

// The animation reads a single normalized peak without rerendering the editor.
export const PlaybackLevel = createContext<RefObject<number> | null>(null);

// Prime Web Audio during the user gesture, before the first network call.
export function prepareAudio() {
  try {
    const audio = new AudioContext({ latencyHint: "interactive" });
    void audio.resume().catch(() => {});
    return audio;
  } catch {
    // The player also offers a manual start if playback is blocked.
    return null;
  }
}
