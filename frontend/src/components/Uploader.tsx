import { useCallback, useEffect, useRef, useState } from "react";
import {
  Upload,
  AudioLines,
  ArrowRight,
  FileAudio2,
  Cpu,
  Languages,
  LockKeyhole,
  X,
  ChevronDown,
  Play,
  Youtube,
  Link2,
  Captions,
} from "lucide-react";
import { api, type Health, languages, json } from "../api/client";
import { youtubeId } from "../sync/youtubeId";
import "./Uploader.css";

function Wave({ video = false }: { video?: boolean }) {
  return (
    <div aria-hidden className="wave">
      <div>
        {Array.from({ length: 89 }, (_, i) => {
          const d = Math.abs(44 - i);
          const peak =
            Math.exp(-Math.pow((d - 12) / 9, 2)) +
            0.4 * Math.exp(-Math.pow((d - 28) / 6, 2));
          return (
            <i
              key={i}
              style={{
                height:
                  4 +
                  peak * (17 + Math.pow(Math.cos(i * 1.63 + 0.8), 2) * 51) +
                  Math.sin(i * 12) ** 2 * 6,
                opacity: 1 - d / 50,
              }}
            />
          );
        })}
      </div>
      <span>
        {video ? (
          <Youtube size={39} />
        ) : (
          <AudioLines size={35} strokeWidth={2.35} />
        )}
      </span>
    </div>
  );
}

export function Uploader({
  health,
  open,
  retryVideo,
  clearError,
}: {
  health?: Health;
  open: (id: string, audio?: AudioContext | null) => void;
  retryVideo?: string | null;
  clearError: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [video, setVideo] = useState(!!retryVideo);
  const [url, setUrl] = useState(
    retryVideo ? "https://youtu.be/" + retryVideo : "",
  );
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState("");
  const [model, setModel] = useState("small");
  const [lang, setLang] = useState("auto");
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  function selectSource(isVideo: boolean) {
    setVideo(isVideo);
    setError("");
    clearError();
  }

  async function generate(value: string) {
    if (sending || health?.ffmpeg === false) return;
    clearError();
    const id = youtubeId(value);
    if (!id) {
      setError(
        "Wklej link do pojedynczego filmu, np. z youtube.com lub youtu.be.",
      );
      return;
    }
    setSending(true);
    setError("");
    // Prime the context during the user gesture, before the first network call.
    let audio: AudioContext | null = null;
    try {
      audio = new AudioContext({ latencyHint: "interactive" });
      void audio.resume().catch(() => {});
    } catch {
      // The player also offers a manual start if playback is blocked.
    }
    try {
      const data = await api<{ job_id: string }>(
        "/jobs/youtube",
        json({ video_id: id }),
      );
      open(data.job_id, audio);
    } catch (e) {
      if (audio) void audio.close();
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  }
  useEffect(() => {
    if (health) setModel(health.whisper_model);
  }, [health]);
  useEffect(() => {
    if (file) {
      const url = URL.createObjectURL(file);
      setPreview(url);
      return () => URL.revokeObjectURL(url);
    }
  }, [file]);

  const choose = useCallback(
    (picked?: File) => {
      if (!picked || sending) return;
      setFile(undefined);
      if (!/\.(mp3|wav|ogg|m4a)$/i.test(picked.name))
        return setError("Wybierz plik MP3, WAV, M4A lub OGG.");
      if (!picked.size || picked.size > 200 * 1024 * 1024)
        return setError("Plik jest pusty lub przekracza limit 200 MB.");
      setError("");
      setFile(picked);
    },
    [sending],
  );
  useEffect(() => {
    if (video || sending) return;
    function pasteFile(e: ClipboardEvent) {
      const picked = e.clipboardData?.files[0];
      if (!picked || document.querySelector("dialog[open]")) return;
      e.preventDefault();
      choose(picked);
    }
    document.addEventListener("paste", pasteFile);
    return () => document.removeEventListener("paste", pasteFile);
  }, [choose, video, sending]);
  async function example() {
    try {
      const response = await fetch("/api/sample");
      if (!response.ok) throw Error();
      choose(
        new File([await response.blob()], "demo.mp3", { type: "audio/mpeg" }),
      );
    } catch {
      setError(
        "Nie udało się wczytać przykładu. Sprawdź połączenie z serwerem.",
      );
    }
  }
  async function submit() {
    if (!file) return;
    const body = new FormData();
    const type: Record<string, string> = {
      mp3: "audio/mpeg",
      wav: "audio/wav",
      m4a: "audio/mp4",
      ogg: "audio/ogg",
    };
    const ext = file.name.split(".").pop()!.toLowerCase();
    body.append(
      "file",
      file.type ? file : file.slice(0, file.size, type[ext]),
      file.name,
    );
    body.append("whisper_model", model);
    body.append("source_lang", lang);
    setSending(true);
    setError("");
    try {
      const data = await api<{ job_id: string }>("/jobs", {
        method: "POST",
        body,
      });
      open(data.job_id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  }

  return (
    <>
      <div className="title">
        <div>
          <h1>Wybierz źródło</h1>
          <p>Dodaj nagranie lub wklej link do filmu z napisami.</p>
        </div>
        {!video && (
          <button
            className="secondary example"
            onClick={example}
            disabled={sending}
          >
            <Play size={16} /> Użyj przykładu
          </button>
        )}
      </div>
      <div className="panel upload">
        <div
          className="source-options"
          role="group"
          aria-label="Źródło nagrania"
        >
          <button
            aria-pressed={!video}
            onClick={() => selectSource(false)}
            disabled={sending}
          >
            <FileAudio2 size={19} /> Plik audio
          </button>
          <button
            aria-pressed={video}
            onClick={() => selectSource(true)}
            disabled={sending}
          >
            <Youtube size={22} /> Link YouTube
          </button>
        </div>
        {video ? (
          <form
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              void generate(url);
            }}
          >
            <div className="drop video-source">
              <Wave video />
              <h2>
                <label htmlFor="video-url">Wklej link do filmu</label>
              </h2>
              <p>
                Po wklejeniu linku automatycznie przetłumaczymy napisy i
                wygenerujemy polskiego lektora.
              </p>
              <div className="video-entry">
                <div>
                  <Link2 size={19} />
                  <input
                    id="video-url"
                    type="url"
                    inputMode="url"
                    autoComplete="off"
                    autoFocus
                    disabled={sending}
                    value={url}
                    placeholder="https://youtu.be/…"
                    onPaste={(e) => {
                      const value = e.clipboardData.getData("text").trim();
                      if (!value) return;
                      e.preventDefault();
                      setUrl(value);
                      void generate(value);
                    }}
                    onChange={(e) => {
                      const value = e.target.value;
                      setUrl(value);
                      setError("");
                      clearError();
                      // Some mobile keyboards insert a copied URL as a single input event.
                      if (value.length > url.length + 12 && youtubeId(value))
                        void generate(value);
                    }}
                  />
                </div>
                <button
                  className="primary"
                  disabled={!url.trim() || health?.ffmpeg === false || sending}
                >
                  {sending ? "Uruchamianie…" : "Generuj lektora"}{" "}
                  <ArrowRight size={18} />
                </button>
              </div>
            </div>
            {error && <p role="alert">{error}</p>}
            <div className="actions video-notes">
              <small>
                <Captions size={17} /> Film musi mieć dostępne napisy.
              </small>
              <small>
                <LockKeyhole size={15} /> Tłumaczenie i synteza głosu odbywają
                się lokalnie
              </small>
            </div>
          </form>
        ) : (
          <>
            <div
              className={"drop" + (drag ? " over" : "")}
              onDragOver={(e) => {
                e.preventDefault();
                setDrag(true);
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                choose(e.dataTransfer.files[0]);
              }}
            >
              <input
                type="file"
                hidden
                ref={input}
                accept=".mp3,.wav,.m4a,.ogg"
                onChange={(e) => {
                  choose(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
              {file ? (
                <>
                  <FileAudio2 size={40} color="var(--accent)" />
                  <h2>{file.name}</h2>
                  <audio controls src={preview} />
                  <button
                    className="link"
                    disabled={sending}
                    onClick={() => setFile(undefined)}
                  >
                    <X size={15} />
                    Usuń plik
                  </button>
                </>
              ) : (
                <>
                  <Wave />
                  <h2>Przeciągnij lub wklej plik audio</h2>
                  <p>
                    MP3, WAV, M4A lub OGG <span>•</span> do 200 MB
                  </p>
                  <button
                    className="primary"
                    onClick={() => input.current?.click()}
                  >
                    <Upload size={18} />
                    Wybierz plik
                  </button>
                </>
              )}
            </div>
            {error && <p role="alert">{error}</p>}
            <div className="fields">
              <label>
                <span>
                  <Languages />
                  Język nagrania
                </span>
                <div className="select">
                  <select
                    disabled={sending}
                    value={lang}
                    onChange={(e) => setLang(e.target.value)}
                  >
                    <option value="auto">Wykryj automatycznie</option>
                    {languages.map(([code, label]) => (
                      <option key={code} value={code}>
                        {label}
                      </option>
                    ))}
                  </select>
                  <ChevronDown />
                </div>
              </label>
              <label>
                <span>
                  <Cpu />
                  Model Whisper{" "}
                  <small className="model-note">szybciej ↔ dokładniej</small>
                </span>
                <div className="select">
                  <select
                    disabled={sending}
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                  >
                    <option value="tiny">Tiny — najszybszy</option>
                    <option value="base">Base — szybki</option>
                    <option value="small">Small — zrównoważony</option>
                    <option value="medium">Medium — dokładny</option>
                    <option value="large-v3">
                      Large v3 — najdokładniejszy
                    </option>
                  </select>
                  <ChevronDown />
                </div>
              </label>
            </div>
            <div className="actions">
              <small>
                <LockKeyhole size={15} />
                Transkrypcja odbywa się lokalnie
              </small>
              <button
                disabled={!health?.ffmpeg || !file || sending}
                className="primary"
                onClick={submit}
              >
                {sending ? "Wysyłanie…" : "Rozpocznij transkrypcję"}
                <ArrowRight size={18} />
              </button>
            </div>
          </>
        )}
      </div>
    </>
  );
}
