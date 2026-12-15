export interface Health {
  ffmpeg: boolean;
  cuda: boolean;
  message: string | null;
  whisper_model: string;
  providers: string[];
  xtts: boolean;
}
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch("/api" + path, init);
  } catch {
    throw new Error(
      "Brak połączenia z serwerem. Sprawdź, czy aplikacja jest uruchomiona.",
    );
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : "Serwer nie odpowiada. Spróbuj ponownie.",
    );
  }
  return response.json();
}

export const languages = [
  ["pl", "Polski"],
  ["en", "Angielski"],
  ["de", "Niemiecki"],
  ["es", "Hiszpański"],
  ["fr", "Francuski"],
  ["it", "Włoski"],
  ["uk", "Ukraiński"],
  ["cs", "Czeski"],
  ["ru", "Rosyjski"],
  ["ja", "Japoński"],
];
export interface Job {
  job_id: string;
  filename: string;
  stage: string;
  message: string;
  error: string | null;
  progress: number;
  source_lang: string | null;
  target_lang: string | null;
  duration: number;
  provider: string | null;
  engine: string | null;
  voice: string | null;
  max_tempo: number;
  speaker_voices: Record<number, string>;
}
export interface Segment {
  id: number;
  start: number;
  end: number;
  text: string;
  translated_text: string;
  edited: boolean;
  overflow: boolean;
  tts_file: string | null;
  speaker: number | null;
}
export function time(t: number) {
  const s = Math.floor(t);
  return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
    .slice(s >= 3600 ? 0 : 1)
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
export function busy(job?: Job) {
  return (
    !!job &&
    ["uploaded", "transcribing", "translating", "synthesizing"].includes(
      job.stage,
    )
  );
}
export function json(data: unknown, method = "POST"): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
}
