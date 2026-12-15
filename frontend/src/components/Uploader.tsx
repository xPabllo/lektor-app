import { useCallback, useEffect, useRef, useState } from "react";
import {
  Upload,
  AudioLines,
  ArrowRight,
  FileAudio2,
  Cpu,
  Languages,
  X,
  ChevronDown,
  CirclePlay,
  Youtube,
  Link2,
  Captions,
} from "lucide-react";
import { api, type Health, languages, json } from "../api/client";
import { youtubeId } from "../sync/youtubeId";
import { prepareAudio } from "../playbackLevel";
import "./Uploader.css";
import { SourceArt } from "./SourceArt";
import { StudioStatus } from "./Header";
import { TrackPlayer } from "./TrackPlayer";
import { YouTubeOptions, defaultYouTubeSettings } from "./YouTubeOptions";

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
  const [settings, setSettings] = useState(defaultYouTubeSettings);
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
    const audio = prepareAudio();
    try {
      const data = await api<{ job_id: string }>(
        "/jobs/youtube",
        json({
          video_id: id,
          source_lang: settings.source_lang || undefined,
          voice: settings.voice,
        }),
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
      <div className="panel upload" data-source={video ? "video" : "audio"}>
        <div className="source-row">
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
              <AudioLines size={19} /> Plik audio
            </button>
            <button
              aria-pressed={video}
              onClick={() => selectSource(true)}
              disabled={sending}
            >
              <Youtube size={22} /> Link YouTube
            </button>
          </div>
          {!video && (
            <button
              type="button"
              className="example"
              title="Użyj przykładu"
              aria-label="Użyj przykładu"
              onClick={example}
              disabled={sending}
            >
              <CirclePlay size={17} /> Użyj przykładu
            </button>
          )}
        </div>
        {video ? (
          <form
            className="source-pane"
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              void generate(url);
            }}
          >
            <div className="drop video-source">
              <SourceArt video />
              <h2>
                <label htmlFor="video-url">Wklej link do filmu</label>
              </h2>
              <p>
                Po wklejeniu linku automatycznie przygotujemy polskiego lektora.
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
            <YouTubeOptions
              settings={settings}
              onChange={setSettings}
              disabled={sending}
              languages={health?.caption_languages || []}
            />
            <div className="video-notes">
              <Captions size={18} />
              <span>
                Film musi mieć publiczne napisy. Mogą być dodane przez autora
                lub wygenerowane przez YouTube.
              </span>
            </div>
          </form>
        ) : (
          <div className="source-pane">
            <div
              className={
                "drop" + (file ? " loaded" : " empty") + (drag ? " over" : "")
              }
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
                  <div className="file-title">
                    <FileAudio2 size={21} />
                    <h2>{file.name}</h2>
                    <small>
                      {(file.size / (1024 * 1024)).toLocaleString("pl-PL", {
                        maximumFractionDigits: 2,
                      })}{" "}
                      MB
                    </small>
                    <button
                      className="icon"
                      title="Usuń plik"
                      aria-label="Usuń plik"
                      disabled={sending}
                      onClick={() => setFile(undefined)}
                    >
                      <X size={18} />
                    </button>
                  </div>
                  {preview && <TrackPlayer src={preview} />}
                </>
              ) : (
                <>
                  <SourceArt />
                  <h2>
                    {drag
                      ? "Upuść plik tutaj"
                      : "Przeciągnij lub wklej plik audio"}
                  </h2>
                  <p>
                    MP3, WAV, M4A lub OGG <span>·</span> do 200 MB
                  </p>
                  <button
                    className="secondary browse"
                    disabled={sending}
                    onClick={() => input.current?.click()}
                  >
                    <Upload size={16} /> Wybierz plik
                  </button>
                </>
              )}
            </div>
            {error && <p role="alert">{error}</p>}
            <div className="fields source-fields">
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

              <button
                disabled={!health?.ffmpeg || !file || sending}
                className="primary"
                onClick={submit}
              >
                {sending ? "Wysyłanie…" : "Rozpocznij transkrypcję"}
                <ArrowRight size={18} />
              </button>
            </div>
          </div>
        )}
      </div>
      <StudioStatus health={health} video={video} />
    </>
  );
}
