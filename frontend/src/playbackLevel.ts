import { createContext, type RefObject } from "react";

// The animation reads a single normalized peak without rerendering the editor.
export const PlaybackLevel = createContext<RefObject<number> | null>(null);
