import { useEffect, useRef, useState } from "react";
import {
  AudioLines,
  ChevronDown,
  Gauge,
  Headphones,
  Mic,
  Play,
  RotateCw,
  Square,
  Users,
} from "lucide-react";
import { api } from "../api/client";
import "./VoicePicker.css";

export interface VoiceSettings {
  engine: string;
  voice: string;
  max_tempo: number;
  speaker_voices?: Record<number, string>;
}

interface Voice {
  id: string;
  name: string;
}

interface Props {
  base: string;
  xtts: boolean;
  linkOnly?: boolean;
  speakers: number[];
  diarize: () => void;
  lang: string;
  settings: VoiceSettings;
  setSettings: (next: VoiceSettings) => void;
  disabled: boolean;
  generate: () => void;
  repeat: boolean;
  onError: (message: string) => void;
}

const cloneLanguages = new Set([
  "pl",
  "en",
  "fr",
  "es",
  "de",
  "it",
  "cs",
  "ru",
  "ja",
]);
const originalVoice: Voice[] = [{ id: "original", name: "Głos z nagrania" }];

export function VoicePicker({
  base,
  xtts,
  linkOnly = false,
  speakers,
  diarize,
  lang,
  settings,
  setSettings,
  disabled,
  generate,
  repeat,
  onError,
}: Props) {
  const canClone = !linkOnly && xtts && cloneLanguages.has(lang);
  const engine =
    canClone && settings.engine === "xtts"
      ? "xtts"
      : lang === "pl" && settings.engine === "matcha"
        ? "matcha"
        : lang !== "ja" && settings.engine === "piper"
          ? "piper"
          : "edge-tts";
  const cloning = engine === "xtts";
  const query = new URLSearchParams({ engine, lang }).toString();
  const [list, setList] = useState<{ query: string; voices: Voice[] }>();
  const [attempt, setAttempt] = useState(0);
  const [sample, setSample] = useState<"idle" | "loading" | "playing">("idle");
  const preview = useRef<AbortController | null>(null);
  const voices = cloning
    ? originalVoice
    : list?.query === query
      ? list.voices
      : undefined;
  const voice =
    voices?.find((v) => v.id === settings.voice)?.id ?? voices?.[0]?.id ?? "";
  const tempo = settings.max_tempo ?? 1.15;
  const speed = tempo.toFixed(2).replace(".", ",") + "×";
  const mapping = settings.speaker_voices ?? {};
  const separate =
    !linkOnly &&
    !cloning &&
    speakers.length > 0 &&
    Object.keys(mapping).length > 0;
  const blocked =
    disabled ||
    !voice ||
    voice !== settings.voice ||
    engine !== settings.engine;

  useEffect(() => {
    if (cloning) return;
    const request = new AbortController();
    api<Voice[]>("/voices?" + query, { signal: request.signal })
      .then((voices) => {
        if (!request.signal.aborted) setList({ query, voices });
      })
      .catch((error: Error) => {
        if (request.signal.aborted) return;
        setList({ query, voices: [] });
        onError(error.message);
      });
    return () => request.abort();
  }, [query, attempt, onError, cloning]);

  useEffect(() => {
    if (!voices?.length) return;
    const assigned = Object.entries(settings.speaker_voices ?? {});
    const stale = assigned.some(
      ([id, selected]) =>
        linkOnly ||
        cloning ||
        !speakers.includes(Number(id)) ||
        !voices.some((v) => v.id === selected),
    );
    if (settings.voice !== voice || settings.engine !== engine || stale) {
      setSettings({
        ...settings,
        engine,
        voice,
        speaker_voices:
          stale || settings.engine !== engine ? {} : settings.speaker_voices,
      });
    }
  }, [
    voices,
    settings,
    engine,
    voice,
    setSettings,
    speakers,
    cloning,
    linkOnly,
  ]);

  useEffect(() => {
    setSample("idle");
    return () => preview.current?.abort();
  }, [query, voice, base]);

  function assignVoices(enabled: boolean) {
    const assigned: Record<number, string> = {};
    if (enabled && voices?.length) {
      const start = voices.findIndex((v) => v.id === voice);
      speakers.forEach((id, i) => {
        assigned[id] = voices[(start + i) % voices.length].id;
      });
    }
    setSettings({ ...settings, speaker_voices: assigned });
  }

  function stop() {
    preview.current?.abort();
    preview.current = null;
    setSample("idle");
  }

  async function listen() {
    if (sample !== "idle") return stop();
    const request = new AbortController();
    preview.current = request;
    setSample("loading");
    onError("");
    const fallback =
      "Nie udało się odtworzyć próbki. Spróbuj ponownie lub wybierz inny głos.";
    try {
      const params = new URLSearchParams({ engine, lang, voice });
      if (cloning) params.set("job_id", base.slice(base.lastIndexOf("/") + 1));
      const response = await fetch("/api/preview?" + params, {
        signal: request.signal,
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        if (!request.signal.aborted) {
          stop();
          onError(typeof body.detail === "string" ? body.detail : fallback);
        }
        return;
      }
      const audio = await response.blob();
      if (request.signal.aborted) return;
      const url = URL.createObjectURL(audio);
      const player = new Audio(url);
      request.signal.addEventListener(
        "abort",
        () => {
          player.onended = null;
          player.pause();
          URL.revokeObjectURL(url);
        },
        { once: true },
      );
      player.onended = stop;
      await player.play();
      if (!request.signal.aborted) setSample("playing");
    } catch {
      if (!request.signal.aborted) {
        stop();
        onError(fallback);
      }
    }
  }

  return (
    <div className="voice-picker">
      <div className="fields">
        <label>
          <span>
            <AudioLines />
            Silnik mowy
          </span>
          <div className="select">
            <select
              value={engine}
              disabled={disabled}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  engine: e.target.value,
                  voice: "",
                  speaker_voices: {},
                })
              }
            >
              {lang === "pl" && (
                <option value="matcha">Matcha v2 · lokalnie</option>
              )}
              <option value="edge-tts">Edge TTS · online</option>
              {lang !== "ja" && <option value="piper">Piper · lokalnie</option>}
              {canClone && <option value="xtts">XTTS-v2 · lokalnie</option>}
            </select>
            <ChevronDown />
          </div>
        </label>
        <label>
          <span>
            <Mic />
            {separate ? "Głos domyślny" : "Głos lektora"}
          </span>
          <div className="select">
            <select
              value={voice}
              disabled={disabled || !voice || cloning}
              onChange={(e) =>
                setSettings({ ...settings, voice: e.target.value })
              }
            >
              {!voice && (
                <option value="">
                  {voices ? "Brak głosów" : "Wczytywanie…"}
                </option>
              )}
              {voices?.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name}
                </option>
              ))}
            </select>
            <ChevronDown />
          </div>
        </label>
        <label className="voice-speed">
          <span>
            <Gauge />
            Maksymalne tempo <strong>{speed}</strong>
          </span>
          <input
            type="range"
            min="1"
            max="2"
            step="0.05"
            value={tempo}
            disabled={disabled}
            aria-label="Maksymalne tempo"
            aria-valuetext={speed}
            onChange={(e) =>
              setSettings({ ...settings, max_tempo: e.target.valueAsNumber })
            }
          />
        </label>
      </div>
      {!linkOnly && !cloning && (
        <div className="speaker-options">
          {speakers.length ? (
            <>
              <label className="speaker-toggle">
                <input
                  type="checkbox"
                  checked={separate}
                  disabled={blocked}
                  onChange={(e) => assignVoices(e.target.checked)}
                />
                Przypisz głosy do mówców ({speakers.length})
              </label>
              {separate && (
                <div className="fields speaker-fields">
                  {speakers.map((id) => (
                    <label key={id}>
                      <span>Mówca {id}</span>
                      <div className="select">
                        <select
                          disabled={blocked}
                          value={mapping[id] ?? voice}
                          onChange={(e) =>
                            setSettings({
                              ...settings,
                              speaker_voices: {
                                ...mapping,
                                [id]: e.target.value,
                              },
                            })
                          }
                        >
                          {voices?.map((v) => (
                            <option key={v.id} value={v.id}>
                              {v.name}
                            </option>
                          ))}
                        </select>
                        <ChevronDown />
                      </div>
                    </label>
                  ))}
                </div>
              )}
            </>
          ) : (
            <div className="speaker-detect">
              <button
                type="button"
                className="link"
                disabled={disabled || sample === "loading"}
                onClick={() => {
                  stop();
                  diarize();
                }}
              >
                <Users size={17} /> Rozpoznaj mówców
              </button>
              <p>
                Przypisz różne głosy osobom w nagraniu. Przy pierwszej analizie
                aplikacja pobierze model.
              </p>
            </div>
          )}
        </div>
      )}
      <div className="voice-controls">
        <p>
          {cloning
            ? "XTTS odtworzy barwę głosu z nagrania. Używaj tylko głosów, które masz prawo klonować."
            : engine === "matcha"
              ? "Matcha v2 czyta lokalnie. Przy pierwszym użyciu aplikacja pobierze wybrany głos."
              : engine === "piper"
                ? "Przy pierwszym użyciu Piper pobierze wybrany głos."
                : "Edge TTS wysyła tekst do usługi Microsoft."}
        </p>
        {voices?.length === 0 ? (
          <button
            type="button"
            className="secondary"
            disabled={disabled}
            onClick={() => {
              setList(undefined);
              onError("");
              setAttempt((n) => n + 1);
            }}
          >
            Wczytaj głosy ponownie
          </button>
        ) : (
          <button
            type="button"
            className="secondary"
            disabled={blocked}
            onClick={listen}
            aria-live="polite"
          >
            {sample === "idle" ? (
              <>
                <Headphones size={17} />
                Odsłuchaj próbkę
              </>
            ) : (
              <>
                <Square size={14} fill="currentColor" />
                {sample === "loading" ? "Anuluj ładowanie" : "Zatrzymaj próbkę"}
              </>
            )}
          </button>
        )}
        <button
          type="button"
          className="primary"
          disabled={blocked || sample === "loading"}
          onClick={() => {
            stop();
            generate();
          }}
        >
          {repeat ? (
            <>
              <RotateCw size={17} /> Wygeneruj ponownie
            </>
          ) : (
            <>
              <Play size={17} /> Generuj lektora
            </>
          )}
        </button>
      </div>
    </div>
  );
}
