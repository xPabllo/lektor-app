import { useEffect, useRef, useState } from "react";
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
} from "lucide-react";
import { api, type Health, languages } from "../api/client";

function Wave() {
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
        <AudioLines size={35} strokeWidth={2.35} />
      </span>
    </div>
  );
}

export function Uploader({
  health,
  open,
}: {
  health?: Health;
  open: (id: string) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState("");
  const [model, setModel] = useState("small");
  const [lang, setLang] = useState("auto");
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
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

  function choose(picked?: File) {
    if (!picked || sending) return;
    setFile(undefined);
    if (!/\.(mp3|wav|ogg|m4a)$/i.test(picked.name))
      return setError("Wybierz plik MP3, WAV, M4A lub OGG.");
    if (!picked.size || picked.size > 200 * 1024 * 1024)
      return setError("Plik jest pusty lub przekracza limit 200 MB.");
    setError("");
    setFile(picked);
  }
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
          <h1>Wgraj audio</h1>
          <p>
            Dodaj nagranie, aby przygotować transkrypcję, tłumaczenie i lektora.
          </p>
        </div>
        <button
          className="secondary example"
          onClick={example}
          disabled={sending}
        >
          <Play size={16} /> Użyj przykładu
        </button>
      </div>
      <div className="panel upload">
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
              <h2>Przeciągnij i upuść plik audio</h2>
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
                <option value="large-v3">Large v3 — najdokładniejszy</option>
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
      </div>
    </>
  );
}
