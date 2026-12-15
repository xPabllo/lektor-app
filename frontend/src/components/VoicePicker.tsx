import { useEffect, useRef, useState } from "react";
import {
  AudioLines,
  ChevronDown,
  Gauge,
  Headphones,
  Mic,
  Play,
  Square,
} from "lucide-react";
import { api } from "../api/client";
import "./VoicePicker.css";

export interface VoiceSettings {
  engine: string;
  voice: string;
  max_tempo: number;
}

interface Voice {
  id: string;
  name: string;
}

interface Props {
  lang: string;
  settings: VoiceSettings;
  setSettings: (next: VoiceSettings) => void;
  disabled: boolean;
  generate: () => void;
  onError: (message: string) => void;
}

export function VoicePicker({
  lang,
  settings,
  setSettings,
  disabled,
  generate,
  onError,
}: Props) {
  const engine =
    lang !== "ja" && settings.engine === "piper" ? "piper" : "edge-tts";
  const query = new URLSearchParams({ engine, lang }).toString();
  const [list, setList] = useState<{ query: string; voices: Voice[] }>();
  const [attempt, setAttempt] = useState(0);
  const [sample, setSample] = useState<"idle" | "loading" | "playing">("idle");
  const preview = useRef<AbortController | null>(null);
  const voices = list?.query === query ? list.voices : undefined;
  const voice =
    voices?.find((v) => v.id === settings.voice)?.id ?? voices?.[0]?.id ?? "";
  const tempo = settings.max_tempo ?? 1.35;
  const speed = tempo.toFixed(2).replace(".", ",") + "×";
  const blocked =
    disabled ||
    !voice ||
    voice !== settings.voice ||
    engine !== settings.engine;

  useEffect(() => {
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
  }, [query, attempt, onError]);

  useEffect(() => {
    if (voices && (settings.voice !== voice || settings.engine !== engine)) {
      setSettings({ ...settings, engine, voice });
    }
  }, [voices, settings, engine, voice, setSettings]);

  useEffect(() => {
    setSample("idle");
    return () => preview.current?.abort();
  }, [query, voice]);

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
                setSettings({ ...settings, engine: e.target.value, voice: "" })
              }
            >
              <option value="edge-tts">Edge TTS · online</option>
              {lang !== "ja" && <option value="piper">Piper · lokalnie</option>}
            </select>
            <ChevronDown />
          </div>
        </label>
        <label>
          <span>
            <Mic />
            Głos lektora
          </span>
          <div className="select">
            <select
              value={voice}
              disabled={disabled || !voice}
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
      <div className="voice-controls">
        <p>
          {engine === "piper"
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
          <Play size={17} />
          Generuj lektora
        </button>
      </div>
    </div>
  );
}
