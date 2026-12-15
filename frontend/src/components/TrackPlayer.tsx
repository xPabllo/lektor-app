import { Pause, Play } from "lucide-react";
import { useContext, useEffect, useId, useMemo, useRef, useState } from "react";
import { PlaybackLevel } from "../playbackLevel";
import { time } from "../api/client";
import "./TrackPlayer.css";

const MAX_BYTES = 8 * 1024 * 1024;
const MAX_SECONDS = 180;

async function readPeaks(src: string, signal: AbortSignal) {
  // Only short, size-bounded local recordings get a second decode for display.
  const response = await fetch(src, { signal });
  const bytes = Number(response.headers.get("Content-Length"));
  if (!response.ok || !(bytes > 0 && bytes <= MAX_BYTES)) {
    await response.body?.cancel();
    return;
  }
  const data = await response.arrayBuffer();
  if (signal.aborted || data.byteLength > MAX_BYTES) return;
  const decoder = new OfflineAudioContext(1, 1, 8000);
  const audio = await decoder.decodeAudioData(data);
  if (signal.aborted) return;
  const peaks = new Float32Array(1024);
  for (
    let channel = 0;
    channel < Math.min(2, audio.numberOfChannels);
    channel++
  ) {
    const samples = audio.getChannelData(channel);
    for (let i = 0; i < samples.length; i++) {
      const bin = Math.floor((i * peaks.length) / samples.length);
      peaks[bin] = Math.max(peaks[bin], Math.abs(samples[i]));
    }
  }
  return peaks;
}

function bars(width: number, peaks?: Float32Array) {
  const count = Math.max(1, Math.floor(width / 4));
  const max = peaks ? Math.max(...peaks, 0.001) : 1;
  const step = (peaks?.length ?? 0) / count;
  return Array.from({ length: count }, (_, i) => {
    // When the waveform is unavailable, show regular timeline ticks.
    let height = i % 5 === 0 ? 13 : 6;
    if (peaks) {
      const group = peaks.subarray(
        Math.floor(i * step),
        Math.floor((i + 1) * step),
      );
      const peak = Math.max(0, ...group) / max;
      height = 2 + 34 * Math.sqrt(peak);
    }
    return `M${((i + 0.5) * width) / count} ${22 - height / 2}v${height}`;
  }).join("");
}

function Recording({ src }: { src: string }) {
  const level = useContext(PlaybackLevel);
  const audio = useRef<HTMLAudioElement>(null);
  const timeline = useRef<HTMLDivElement>(null);
  const gradient = useId();
  const [width, setWidth] = useState(280);
  const [peaks, setPeaks] = useState<Float32Array>();
  const [duration, setDuration] = useState(0);
  const [position, setPosition] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState("");
  const short = duration > 0 && duration <= MAX_SECONDS;
  const path = useMemo(
    () => bars(width, short ? peaks : undefined),
    [width, peaks, short],
  );
  const progress = duration ? Math.min(1, position / duration) : 0;
  const loading = !error && (!duration || waiting);

  useEffect(() => {
    if (!level || !playing || waiting || !short || !peaks) return;
    const index = Math.floor(progress * peaks.length);
    level.current = Math.min(1, (peaks[index] || 0) * 1.8);
    return () => {
      level.current = 0;
    };
  }, [level, peaks, playing, progress, short, waiting]);

  useEffect(() => {
    const player = audio.current!;
    const observer = new ResizeObserver(([entry]) => {
      setWidth(Math.max(1, Math.round(entry.contentRect.width)));
    });
    observer.observe(timeline.current!);
    return () => {
      observer.disconnect();
      player.pause();
    };
  }, []);

  useEffect(() => {
    if (!short || !window.OfflineAudioContext) return;
    const controller = new AbortController();
    const { signal } = controller;
    readPeaks(src, signal)
      .then((result) => {
        if (!signal.aborted) setPeaks(result);
      })
      .catch(() => {
        // A missing decoder or a failed optional fetch must not block playback.
      });
    return () => controller.abort();
  }, [src, short]);

  useEffect(() => {
    if (
      !playing ||
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    )
      return;
    const timer = window.setInterval(() => {
      if (audio.current) setPosition(audio.current.currentTime);
    }, 50);
    return () => window.clearInterval(timer);
  }, [playing]);

  async function toggle() {
    const player = audio.current!;
    if (!player.paused) {
      player.pause();
      return;
    }
    setError("");
    try {
      if (player.error) player.load();
      await player.play();
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      setError("Nie udało się odtworzyć nagrania. Spróbuj ponownie.");
    }
  }

  function seek(seconds: number) {
    const next = Math.max(0, Math.min(duration, seconds));
    audio.current!.currentTime = next;
    setPosition(next);
  }

  return (
    <div className="track-player" role="group" aria-label="Odtwarzacz audio">
      <audio
        ref={audio}
        src={src}
        preload="metadata"
        onDurationChange={({ currentTarget }) => {
          if (Number.isFinite(currentTarget.duration))
            setDuration(currentTarget.duration);
        }}
        onPlay={() => setPlaying(true)}
        onPlaying={() => setWaiting(false)}
        onWaiting={() => setWaiting(true)}
        onPause={() => {
          setPlaying(false);
          setWaiting(false);
        }}
        onTimeUpdate={({ currentTarget }) =>
          setPosition(currentTarget.currentTime)
        }
        onError={() => {
          setPlaying(false);
          setError("Odsłuch niedostępny. Sprawdź plik lub spróbuj ponownie.");
        }}
      />
      <div className="track-line">
        <button
          type="button"
          className="track-toggle"
          aria-label={playing ? "Wstrzymaj nagranie" : "Odtwórz nagranie"}
          onClick={toggle}
        >
          {playing ? (
            <Pause fill="currentColor" size={18} />
          ) : (
            <Play fill="currentColor" size={18} />
          )}
        </button>
        <div className="track-timeline" ref={timeline}>
          <svg
            aria-hidden="true"
            viewBox={`0 0 ${width} 44`}
            preserveAspectRatio="none"
          >
            <defs>
              <linearGradient
                id={gradient}
                gradientUnits="userSpaceOnUse"
                x1="0"
                x2={width}
              >
                <stop offset={progress} stopColor="var(--brand, #ff702e)" />
                <stop offset={progress} stopColor="currentColor" />
              </linearGradient>
            </defs>
            <path
              d={path}
              fill="none"
              stroke={`url(#${gradient})`}
              strokeWidth="2.4"
              strokeLinecap="round"
            />
            <line
              x1={progress * width}
              x2={progress * width}
              y1="2"
              y2="42"
              stroke="var(--accent)"
              strokeWidth="2"
            />
          </svg>
          <input
            type="range"
            min="0"
            max={duration || 1}
            step="any"
            value={position}
            aria-label="Pozycja nagrania"
            aria-valuetext={`${time(position)} z ${time(duration)}`}
            disabled={!duration || Boolean(error)}
            onChange={(event) => seek(event.target.valueAsNumber)}
            onKeyDown={(event) => {
              if (
                !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(
                  event.key,
                )
              )
                return;
              event.preventDefault();
              const forward =
                event.key === "ArrowRight" || event.key === "ArrowUp";
              seek(position + (forward ? 1 : -1) * (event.shiftKey ? 5 : 1));
            }}
          />
        </div>
        {loading ? (
          <span className="track-clock" role="status">
            Ładowanie…
          </span>
        ) : (
          <span className="track-clock" aria-hidden="true">
            <b>{time(position)}</b>
            <span>/</span>
            {duration ? time(duration) : "–:––"}
          </span>
        )}
      </div>
      {error && <div role="alert">{error}</div>}
    </div>
  );
}

export function TrackPlayer({ src }: { src: string }) {
  return src ? <Recording key={src} src={src} /> : null;
}
