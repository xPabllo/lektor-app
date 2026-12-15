import { useEffect, useMemo, useRef, useState } from "react";
import {
  Captions,
  ChevronDown,
  Headphones,
  Languages,
  LoaderCircle,
  Mic,
  Square,
} from "lucide-react";
import type { Job } from "../api/client";
import "./YouTubeOptions.css";

export type YouTubeSettings = { source_lang: string; voice: string };
export const defaultYouTubeSettings: YouTubeSettings = {
  source_lang: "",
  voice: "male_voxcpm_2",
};

const voices = [
  {
    engine: "matcha",
    name: "Matcha v2 · lokalnie",
    options: [
      ["male_voxcpm_2", "Matcha v2 · męski"],
      ["female_voxcpm_2", "Matcha v2 · żeński"],
    ],
  },
  {
    engine: "piper",
    name: "Piper · lokalnie",
    options: [
      ["pl_PL-gosia-medium", "Gosia"],
      ["pl_PL-darkman-medium", "Darkman"],
    ],
  },
];

function provider(voice: string) {
  return voices.find((group) => group.options.some(([id]) => id === voice))
    ?.engine;
}

const names = new Intl.DisplayNames("pl", { type: "language" });
function languageName(code: string) {
  try {
    const name = names.of(code.replaceAll("_", "-")) || code;
    return name.charAt(0).toLocaleUpperCase("pl") + name.slice(1);
  } catch {
    return code.toUpperCase();
  }
}

function Preview({ voice, disabled }: { voice: string; disabled: boolean }) {
  const [state, setState] = useState<"idle" | "loading" | "playing">("idle");
  const [error, setError] = useState("");
  const current = useRef<AbortController | null>(null);
  const label = {
    idle: "Odsłuchaj próbkę",
    loading: "Anuluj ładowanie próbki",
    playing: "Zatrzymaj próbkę",
  }[state];

  useEffect(() => {
    setState("idle");
    setError("");
    return () => current.current?.abort();
  }, [voice, disabled]);

  function stop() {
    current.current?.abort();
    current.current = null;
    setState("idle");
  }

  async function listen() {
    if (state !== "idle") return stop();
    const engine = provider(voice);
    if (!engine) return;
    const request = new AbortController();
    const { signal } = request;
    current.current = request;
    setState("loading");
    setError("");
    try {
      const params = new URLSearchParams({ lang: "pl", engine, voice });
      const response = await fetch("/api/preview?" + params, { signal });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        if (!signal.aborted && typeof body.detail === "string") {
          stop();
          setError(body.detail);
          return;
        }
        throw new Error();
      }
      const data = await response.blob();
      if (signal.aborted) return;
      const url = URL.createObjectURL(data);
      const player = new Audio(url);
      signal.addEventListener(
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
      if (!signal.aborted) setState("playing");
    } catch {
      if (signal.aborted) return;
      stop();
      setError("Próbka niedostępna. Spróbuj ponownie lub wybierz inny głos.");
    }
  }

  return (
    <>
      <button
        type="button"
        className="secondary yt-preview"
        disabled={disabled}
        aria-label={label}
        title={label}
        onClick={listen}
      >
        {state === "idle" ? (
          <Headphones size={17} />
        ) : state === "loading" ? (
          <LoaderCircle size={17} />
        ) : (
          <Square size={13} fill="currentColor" />
        )}
        <span>
          {state === "idle"
            ? "Próbka"
            : state === "loading"
              ? "Anuluj"
              : "Stop"}
        </span>
      </button>
      <span role="status" className="sr-only">
        {state === "loading"
          ? "Ładowanie próbki…"
          : state === "playing"
            ? "Odtwarzanie próbki"
            : ""}
      </span>
      {error && <div role="alert">{error}</div>}
    </>
  );
}

interface OptionsProps {
  settings: YouTubeSettings;
  onChange: (s: YouTubeSettings) => void;
  disabled: boolean;
  languages: string[];
}

export function YouTubeOptions({
  settings,
  onChange,
  disabled,
  languages,
}: OptionsProps) {
  const options = useMemo(() => {
    const sorted = Array.from(new Set(languages.filter(Boolean)), (code) => ({
      code,
      label: languageName(code),
    }));
    return sorted.sort(
      (a, b) =>
        Number(b.code === "en") - Number(a.code === "en") ||
        a.label.localeCompare(b.label, "pl"),
    );
  }, [languages]);

  return (
    <div className="fields youtube-options">
      <label>
        <span>
          <Languages />
          Język oryginału
        </span>
        <div className="select">
          <select
            value={settings.source_lang}
            disabled={disabled}
            onChange={(e) =>
              onChange({ ...settings, source_lang: e.target.value })
            }
          >
            <option value="">Wykryj automatycznie</option>
            {options.map(({ code, label }) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
          <ChevronDown />
        </div>
      </label>
      <div className="yt-voice">
        <label>
          <span>
            <Mic />
            Polski lektor
          </span>
          <div className="select">
            <select
              value={settings.voice}
              disabled={disabled}
              onChange={(e) => onChange({ ...settings, voice: e.target.value })}
            >
              {voices.map((group) => (
                <optgroup key={group.engine} label={group.name}>
                  {group.options.map(([id, label]) => (
                    <option key={id} value={id}>
                      {label}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
            <ChevronDown />
          </div>
        </label>
        <Preview voice={settings.voice} disabled={disabled} />
      </div>
    </div>
  );
}

interface ImportProps {
  job: Job;
  wordTiming: boolean;
  languages: string[];
  disabled: boolean;
  onImport: (s: YouTubeSettings) => void;
}

function ImportForm({ job, languages, disabled, onImport }: ImportProps) {
  const [settings, setSettings] = useState<YouTubeSettings>(() => ({
    source_lang:
      job.source_lang && languages.includes(job.source_lang)
        ? job.source_lang
        : "",
    voice:
      job.voice && provider(job.voice)
        ? job.voice
        : defaultYouTubeSettings.voice,
  }));
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!disabled) onImport(settings);
      }}
    >
      <YouTubeOptions
        settings={settings}
        onChange={setSettings}
        disabled={disabled}
        languages={languages}
      />
      <div className="yt-import-actions">
        <p>
          Pobierz napisy z czasami słów, jeśli udostępnia je YouTube. Nowa
          wersja otrzyma świeże tłumaczenie. Poprzednia pozostanie w historii.
        </p>
        <button type="submit" className="primary" disabled={disabled}>
          Pobierz napisy i wygeneruj
        </button>
      </div>
    </form>
  );
}

export function ChangeCaptions(props: ImportProps) {
  const { job, wordTiming } = props;
  const [open, setOpen] = useState(false);
  if (!job.video_id) return null;
  return (
    <details
      className="yt-change-captions"
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary>
        <span>
          <Captions size={18} />
          <span>
            Napisy źródłowe
            {job.source_lang && <> · {languageName(job.source_lang)}</>}
            <small>
              {wordTiming
                ? "Synchronizacja według czasów słów"
                : "Synchronizacja według wierszy napisów"}
            </small>
          </span>
        </span>
        <span>
          {open ? "Zwiń" : "Odśwież lub zmień język"} <ChevronDown size={16} />
        </span>
      </summary>
      {open && <ImportForm key={job.job_id} {...props} />}
    </details>
  );
}
