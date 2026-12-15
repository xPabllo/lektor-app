import { useEffect, useRef, useState } from "react";
import { Link2, Mic, MicOff, RotateCcw, Youtube } from "lucide-react";
import { api } from "../api/client";
import { youtubeId } from "../sync/youtubeId";
import { createPlayer, type YTPlayer } from "../sync/youtube";
import {
  DubSyncEngine,
  type Cue,
  type SyncSettings,
} from "../sync/DubSyncEngine";
import { decodeCues, savedOffset, saveOffset } from "../sync/loadAudio";
import "./YouTubeDub.css";

interface Caption {
  cue: Cue | null;
  t: number;
}

function Karaoke({ cue, t }: Caption) {
  if (!cue)
    return <div className="caption muted">Tu pojawi się aktualne zdanie.</div>;
  const words = cue.translated_text.split(/\s+/);
  const current = Math.floor(
    (Math.max(0, t - cue.start) / cue.duration) * words.length,
  );
  return (
    <div className="caption">
      <p>
        {words.map((word, i) => (
          <span key={i} className={i <= current ? "sung" : ""}>
            {word}{" "}
          </span>
        ))}
      </p>
      <small>{cue.text}</small>
    </div>
  );
}

function Player({ id, base }: { id: string; base: string }) {
  const mount = useRef<HTMLDivElement>(null);
  const player = useRef<YTPlayer | null>(null);
  const engine = useRef<DubSyncEngine | null>(null);
  const context = useRef<AudioContext | null>(null);
  const request = useRef<AbortController | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [caption, setCaption] = useState<Caption>({ cue: null, t: 0 });
  const [enabled, setEnabled] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [settings, setSettings] = useState<SyncSettings>(() => ({
    offset: savedOffset(id),
    originalVolume: 25,
    dubVolume: 100,
    ducking: false,
  }));
  const current = useRef(settings);
  useEffect(() => {
    let disposed = false;
    createPlayer(
      mount.current!,
      id,
      (state) => {
        if (!disposed) engine.current?.setState(state);
      },
      (message) => {
        if (!disposed) {
          release();
          setEnabled(false);
          setReady(false);
          setError(message);
        }
      },
    )
      .then((instance) => {
        if (disposed) {
          instance.destroy();
          return;
        }
        player.current = instance;
        setReady(true);
      })
      .catch((e: Error) => {
        if (!disposed) setError(e.message);
      });
    function release() {
      request.current?.abort();
      engine.current?.destroy();
      if (context.current) void context.current.close();
      context.current = null;
      engine.current = null;
    }
    return () => {
      disposed = true;
      release();
      player.current?.destroy();
      player.current = null;
    };
  }, [id]);

  function adjust(delta: Partial<SyncSettings>) {
    const next = { ...settings, ...delta };
    current.current = next;
    setSettings(next);
    if (delta.offset !== undefined) saveOffset(id, next.offset);
    engine.current?.update(next);
  }
  function disable() {
    request.current?.abort();
    engine.current?.destroy();
    engine.current = null;
    if (context.current) void context.current.close();
    context.current = null;
    setCaption({ cue: null, t: 0 });
    setEnabled(false);
    setProgress(null);
  }
  async function start() {
    const yt = player.current;
    if (!yt) return;
    const controller = new AbortController();
    request.current = controller;
    const signal = controller.signal;
    setError("");
    setProgress(0);
    try {
      // Resume in the initiating click, before the first network request.
      const audio = new AudioContext({ latencyHint: "interactive" });
      context.current = audio;
      await audio.resume();
      const cues = await api<Cue[]>(base + "/manifest", { signal });
      const buffers = await decodeCues(audio, cues, signal, setProgress);
      if (signal.aborted) return;
      engine.current = new DubSyncEngine(
        yt,
        audio,
        cues,
        buffers,
        current.current,
        (cue, t) => setCaption({ cue, t }),
      );
      engine.current.setState(yt.getPlayerState());
      setEnabled(true);
      setProgress(null);
    } catch (e) {
      if (signal.aborted) return;
      disable();
      setError(
        e instanceof Error &&
          !(e instanceof DOMException) &&
          !(e instanceof TypeError)
          ? e.message
          : "Nie udało się wczytać głosu. Sprawdź połączenie z aplikacją i spróbuj ponownie.",
      );
    }
  }
  return (
    <>
      {error && <p role="alert">{error}</p>}
      <div className="cinema">
        <div>
          <div className="player" ref={mount} />
          <Karaoke {...caption} />
        </div>
        <div className="controls">
          <button
            className={enabled ? "secondary" : "primary"}
            disabled={!ready}
            onClick={enabled || progress !== null ? disable : start}
          >
            {enabled ? (
              <>
                <MicOff size={17} />
                Wyłącz lektora
              </>
            ) : progress !== null ? (
              "Anuluj ładowanie"
            ) : (
              <>
                <Mic size={17} />
                Włącz lektora
              </>
            )}
          </button>
          {progress !== null && (
            <div role="status">
              Ładowanie dźwięku · {progress}%
              <progress max={100} value={progress} />
            </div>
          )}
          <label>
            Przesunięcie{" "}
            <output>{settings.offset.toFixed(1).replace(".", ",")} s</output>
            <input
              type="range"
              min={-10}
              max={10}
              step={0.1}
              value={settings.offset}
              onChange={(e) => adjust({ offset: e.target.valueAsNumber })}
            />
          </label>
          <button className="link" onClick={() => adjust({ offset: 0 })}>
            <RotateCcw size={14} />
            Wyzeruj przesunięcie
          </button>
          <label>
            Głośność oryginału <output>{settings.originalVolume}%</output>
            <input
              type="range"
              min={0}
              max={100}
              value={settings.originalVolume}
              onChange={(e) =>
                adjust({ originalVolume: e.target.valueAsNumber })
              }
            />
          </label>
          <label>
            Głośność lektora <output>{settings.dubVolume}%</output>
            <input
              type="range"
              min={0}
              max={100}
              value={settings.dubVolume}
              onChange={(e) => adjust({ dubVolume: e.target.valueAsNumber })}
            />
          </label>
          <label className="duck">
            <input
              type="checkbox"
              role="switch"
              checked={settings.ducking}
              onChange={(e) => adjust({ ducking: e.target.checked })}
            />
            Inteligentne ściszanie
          </label>
          <small>
            W przerwach między zdaniami głośność filmu wraca do 80%.
          </small>
        </div>
      </div>
    </>
  );
}

export function YouTubeDub({ base }: { base: string }) {
  const [url, setUrl] = useState("");
  const [video, setVideo] = useState({ id: "", version: 0 });
  const [error, setError] = useState("");
  return (
    <section className="panel youtube">
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          const id = youtubeId(url.trim());
          if (!id) {
            setError("Wklej poprawny link do filmu w YouTube.");
            return;
          }
          setError("");
          setVideo({ id, version: video.version + 1 });
        }}
      >
        <label>
          <span className="field-label">
            <Link2 size={17} />
            Link do filmu
          </span>
          <input
            type="url"
            inputMode="url"
            required
            placeholder="https://www.youtube.com/watch?v=…"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
        </label>
        <button className="primary">
          <Youtube size={20} />
          Wczytaj film
        </button>
      </form>
      <p className="hint">
        Wybierz tę samą wersję filmu, z której pochodzi Twoje nagranie. Po
        włączeniu lektora steruj odtwarzaniem w filmie.
      </p>
      {error && <p role="alert">{error}</p>}
      {video.id && <Player key={video.version} id={video.id} base={base} />}
    </section>
  );
}
