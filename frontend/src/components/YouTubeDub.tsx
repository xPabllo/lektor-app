import { useCallback, useEffect, useRef, useState } from "react";
import {
  Link2,
  Mic,
  MicOff,
  Minus,
  Play,
  Plus,
  RotateCcw,
  Youtube,
} from "lucide-react";
import { api, time } from "../api/client";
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
  const words = cue.translated_text.match(/\s*\S+\s*/gu) ?? [];
  const current = Math.floor(
    (Math.max(0, t - cue.start) / cue.duration) * words.length,
  );
  return (
    <div className="caption">
      <p>
        {words.map((word, i) => (
          <span key={i} className={i <= current ? "sung" : ""}>
            {word}
          </span>
        ))}
      </p>
      <small>{cue.text}</small>
    </div>
  );
}

function Transcript({ base }: { base: string }) {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<Cue[]>();
  const [error, setError] = useState("");

  // Reading is independent of the iframe and requires no audio download.
  useEffect(() => {
    if (!open || items) return;
    const request = new AbortController();
    setError("");
    api<Cue[]>(base + "/manifest", { signal: request.signal })
      .then((rows) => {
        if (!request.signal.aborted) setItems(rows);
      })
      .catch((e: Error) => {
        if (!request.signal.aborted) setError(e.message);
      });
    return () => request.abort();
  }, [base, open, items]);

  return (
    <details
      className="dub-transcript"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>Pełny tekst i tłumaczenie</summary>
      {open &&
        (error ? (
          <div role="alert">{error}</div>
        ) : !items ? (
          <p role="status">Wczytywanie tekstu…</p>
        ) : (
          <ol aria-label="Oryginał i tłumaczenie" tabIndex={0}>
            {items.map((cue) => (
              <li key={cue.id}>
                <span>{time(cue.start)}</span>
                <div>
                  <p>{cue.translated_text}</p>
                  <small>{cue.text}</small>
                </div>
              </li>
            ))}
          </ol>
        ))}
    </details>
  );
}

function VoiceOffset({
  offset,
  onChange,
}: {
  offset: number;
  onChange: (offset: number) => void;
}) {
  // Positive offsets advance the voice relative to the film clock.
  const tenths = Math.round(offset * 10);
  const amount = (Math.abs(tenths) / 10).toFixed(1).replace(".", ",");
  const direction = tenths < 0 ? " później" : tenths > 0 ? " wcześniej" : "";
  const value = amount + " s" + direction;
  return (
    <div className="voice-offset">
      <label>
        Przesunięcie <output>{value}</output>
        <input
          type="range"
          min={-10}
          max={10}
          step={0.1}
          value={offset}
          aria-label="Przesunięcie lektora"
          aria-valuetext={value}
          onChange={(e) => onChange(e.target.valueAsNumber)}
        />
      </label>
      <div className="offset-actions">
        <button
          type="button"
          className="secondary"
          title="Opóźnij lektora o 0,1 s"
          disabled={tenths <= -100}
          onClick={() => onChange((tenths - 1) / 10)}
        >
          <Minus size={14} /> Później<span className="sr-only"> o 0,1 s</span>
        </button>
        <button
          type="button"
          className="secondary"
          aria-label="Wyzeruj przesunięcie"
          title="Wyzeruj przesunięcie"
          disabled={tenths === 0}
          onClick={() => onChange(0)}
        >
          <RotateCcw size={15} />
        </button>
        <button
          type="button"
          className="secondary"
          title="Przesuń lektora o 0,1 s wcześniej"
          disabled={tenths >= 100}
          onClick={() => onChange((tenths + 1) / 10)}
        >
          Wcześniej<span className="sr-only"> o 0,1 s</span> <Plus size={14} />
        </button>
      </div>
    </div>
  );
}

interface Props {
  base: string;
  videoId?: string | null;
  takeAudio?: () => AudioContext | null;
}

function Player({
  id,
  base,
  automatic = false,
  takeAudio,
}: Pick<Props, "base" | "takeAudio"> & { id: string; automatic?: boolean }) {
  const mount = useRef<HTMLDivElement>(null);
  const player = useRef<YTPlayer | null>(null);
  const engine = useRef<DubSyncEngine | null>(null);
  const context = useRef<AudioContext | null>(null);
  const request = useRef<AbortController | null>(null);
  const take = useRef(takeAudio);
  const consumed = useRef(false);
  const [attempt, setAttempt] = useState(0);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [playBlocked, setPlayBlocked] = useState(false);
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
    take.current = takeAudio;
  }, [takeAudio]);

  function adjust(delta: Partial<SyncSettings>) {
    const next = { ...settings, ...delta };
    current.current = next;
    setSettings(next);
    if (delta.offset !== undefined) saveOffset(id, next.offset);
    engine.current?.update(next);
  }
  const release = useCallback(() => {
    request.current?.abort();
    request.current = null;
    engine.current?.destroy();
    engine.current = null;
    if (context.current && context.current.state !== "closed")
      void context.current.close();
    context.current = null;
  }, []);

  const disable = useCallback(() => {
    release();
    setCaption({ cue: null, t: 0 });
    setEnabled(false);
    setProgress(null);
    setPlayBlocked(false);
  }, [release]);

  const start = useCallback(
    async (primed?: AudioContext) => {
      const yt = player.current;
      if (!yt || request.current) return;
      const controller = new AbortController();
      request.current = controller;
      const signal = controller.signal;
      setError("");
      setProgress(0);
      try {
        // Only a user click may create a fresh context. Paste can hand us a running one.
        const audio =
          primed ?? new AudioContext({ latencyHint: "interactive" });
        context.current = audio;
        if (audio.state !== "running") await audio.resume();
        if (signal.aborted) return;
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
        if (automatic) {
          if (audio.state === "running") yt.playVideo();
          else setPlayBlocked(true);
        }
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
    },
    [automatic, base, disable],
  );

  useEffect(() => {
    const connection = new AbortController();
    const { signal } = connection;
    setReady(false);
    setError("");
    disable();
    function failed(message: string) {
      if (signal.aborted) return;
      disable();
      setReady(false);
      setError(message);
    }
    createPlayer(
      mount.current!,
      id,
      (state) => {
        if (state === 1 && context.current?.state === "running")
          setPlayBlocked(false);
        engine.current?.setState(state);
      },
      failed,
      () => setPlayBlocked(true),
      signal,
    )
      .then((instance) => {
        if (signal.aborted) {
          instance.destroy();
          return;
        }
        player.current = instance;
        setReady(true);
        if (!automatic || consumed.current) return;
        consumed.current = true;
        const audio = take.current?.();
        if (audio?.state === "running") void start(audio);
        else if (audio && audio.state !== "closed") void audio.close();
      })
      .catch((e: Error) => failed(e.message));
    return () => {
      connection.abort();
      release();
      player.current?.destroy();
      player.current = null;
    };
  }, [id, attempt, automatic, disable, release, start]);

  function resume() {
    const audio = context.current;
    const yt = player.current;
    if (!audio || !yt) return;
    if (audio.state !== "running") {
      void audio.resume().catch(() => {
        if (context.current === audio) {
          disable();
          setError("Nie udało się wznowić dźwięku. Włącz lektora ponownie.");
        }
      });
    }
    yt.playVideo();
    if (yt.getPlayerState() === 1) setPlayBlocked(false);
  }
  return (
    <>
      {error && (
        <p role="alert">
          {error}{" "}
          {!ready && (
            <button className="link" onClick={() => setAttempt((n) => n + 1)}>
              <RotateCcw size={15} /> Spróbuj ponownie
            </button>
          )}
        </p>
      )}
      <div className="cinema">
        <div>
          <div className="player" ref={mount} />
          <Karaoke {...caption} />
        </div>
        <div className="controls">
          {enabled && playBlocked && (
            <>
              <button className="primary" onClick={resume}>
                <Play size={17} /> Odtwórz z lektorem
              </button>
              <small>
                Jeśli odtwarzanie się nie rozpocznie, kliknij przycisk
                odtwarzania na filmie.
              </small>
            </>
          )}
          <button
            className={enabled ? "secondary" : "primary"}
            disabled={!ready}
            onClick={
              enabled || progress !== null ? disable : () => void start()
            }
          >
            {enabled ? (
              <>
                <MicOff size={17} />
                Wyłącz lektora
              </>
            ) : progress !== null ? (
              "Anuluj ładowanie"
            ) : automatic ? (
              <>
                <Play size={17} />
                {ready || error ? "Odtwórz z lektorem" : "Łączenie z YouTube…"}
              </>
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
          <VoiceOffset
            offset={settings.offset}
            onChange={(offset) => adjust({ offset })}
          />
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

export function YouTubeDub({ base, videoId, takeAudio }: Props) {
  const [url, setUrl] = useState("");
  const [video, setVideo] = useState({ id: "", version: 0 });
  const [error, setError] = useState("");
  if (videoId) {
    return (
      <section className="panel youtube youtube-direct">
        <Player
          key={base + "/" + videoId}
          id={videoId}
          automatic
          base={base}
          takeAudio={takeAudio}
        />
        <p className="hint">
          Steruj filmem w odtwarzaczu YouTube. Lektor reaguje na pauzę,
          wznowienie i przewijanie. Po końcu filmu lektor dokończy wypowiedź.
          Możesz go wyłączyć w każdej chwili.
        </p>
        <Transcript key={base} base={base} />
      </section>
    );
  }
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
      <Transcript key={base} base={base} />
    </section>
  );
}
