import {
  Check,
  CircleHelp,
  X,
  Sun,
  Moon,
  Monitor,
  AudioLines,
  LockKeyhole,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Health } from "../api/client";
import { ProjectHistory } from "./ProjectHistory";

const themes = [
  ["system", "Systemowy", Monitor],
  ["light", "Jasny", Sun],
  ["dark", "Ciemny", Moon],
] as const;

export function Header({
  children,
  historyProps,
  still,
  setStill,
}: {
  children: ReactNode;
  historyProps: React.ComponentProps<typeof ProjectHistory>;
  still: boolean;
  setStill: (value: boolean) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [settings, setSettings] = useState(false);
  const [theme, setTheme] = useState(
    document.documentElement.dataset.theme || "system",
  );
  useEffect(() => {
    if (!settings) return;
    function close(e: Event) {
      if (!menu.current?.contains(e.target as Node)) setSettings(false);
    }
    function dismiss(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setSettings(false);
        trigger.current?.focus();
      }
    }
    window.addEventListener("pointerdown", close);
    window.addEventListener("focusin", close);
    window.addEventListener("keydown", dismiss);
    return () => {
      window.removeEventListener("pointerdown", close);
      window.removeEventListener("focusin", close);
      window.removeEventListener("keydown", dismiss);
    };
  }, [settings]);

  function selectTheme(value: string) {
    document.documentElement.dataset.theme = value;
    setTheme(value);
    try {
      localStorage.setItem("lektor-theme", value);
    } catch {
      /* Session only. */
    }
  }

  return (
    <header>
      <div className="top">
        <div className="brand">
          <img src="/mark.svg" width="37" height="32" alt="" />
          AI Lektor
        </div>
        {children}
        <div className="tools">
          <ProjectHistory {...historyProps} />
          <div className="appearance" ref={menu}>
            <button
              type="button"
              className="icon"
              title="Wygląd i animacje"
              aria-label="Wygląd i animacje"
              ref={trigger}
              aria-expanded={settings}
              onClick={() => setSettings(!settings)}
            >
              <Sun size={20} className="sun" />
              <Moon size={19} className="moon" />
            </button>
            {settings && (
              <div role="group" aria-label="Wygląd" className="appearance-menu">
                <strong>Motyw</strong>
                {themes.map(([value, name, Icon]) => (
                  <button
                    key={value}
                    aria-pressed={theme === value}
                    onClick={() => selectTheme(value)}
                  >
                    <Icon size={16} />
                    {name}
                    {theme === value && <Check size={16} />}
                  </button>
                ))}
                <button
                  role="switch"
                  aria-checked={!still}
                  onClick={() => setStill(!still)}
                >
                  <AudioLines size={17} />
                  Animacja fali <span />
                </button>
                <small className="motion-note">
                  Ruch ograniczony w systemie
                </small>
              </div>
            )}
          </div>
          <button
            className="help"
            onClick={() => dialog.current?.showModal()}
            aria-label="Pomoc"
          >
            <CircleHelp size={19} />
            <span>Pomoc</span>
          </button>
        </div>
        <dialog ref={dialog} aria-labelledby="help-title">
          <button
            className="icon"
            aria-label="Zamknij"
            onClick={() => dialog.current?.close()}
          >
            <X />
          </button>
          <h2 id="help-title">Jak przygotować lektora?</h2>
          <p>
            <strong>Wklej link do filmu na YouTube.</strong> Jeśli napisy są
            dostępne, aplikacja automatycznie przygotuje polskiego lektora
            zsynchronizowanego z filmem. Domyślnie NLLB tłumaczy napisy, a
            Matcha v2 czyta je po polsku. Możesz wybrać język oryginału przed
            wklejeniem linku lub zmienić go pod odtwarzaczem. Aplikacja nie
            pobiera obrazu ani dźwięku z YouTube.
          </p>
          <p>
            <strong>Wgraj własne nagranie.</strong> Kliknij zdanie, aby poprawić
            transkrypcję. Wybierz język tłumaczenia i głos lektora. Gotową
            ścieżkę możesz pobrać lub odtworzyć z filmem, z którego pochodzi
            nagranie.
          </p>
          <p>
            <strong>Wypróbuj inny głos.</strong> W kroku Lektor zmień głos lub
            tempo i kliknij „Wygeneruj ponownie”. W Historii znajdziesz obie
            wersje. Możesz nadać im nazwy i pobrać gotowe ścieżki MP3.
          </p>
          <p>
            Przy pierwszym użyciu aplikacja pobierze modele lokalne. Później
            możesz pracować nad własnym nagraniem offline z NLLB i Piper.
          </p>
        </dialog>
      </div>
    </header>
  );
}

export function StudioStatus({
  health,
  video,
}: {
  health?: Health;
  video?: boolean;
}) {
  return (
    <footer>
      <span>
        <LockKeyhole size={14} />
        {video === undefined
          ? "Pliki projektu są zapisane lokalnie"
          : video
            ? "Tłumaczenie i głos powstają lokalnie"
            : "Transkrypcja odbywa się lokalnie"}
      </span>
      <div className="health" role="status">
        {health ? (
          <>
            <span
              title={health.ffmpeg ? "FFmpeg jest dostępny" : "Brak FFmpeg"}
            >
              <i className={health.ffmpeg ? "ok" : "missing"} />
              FFmpeg
              <span className="sr-only">
                {health.ffmpeg ? " dostępny" : " niedostępny"}
              </span>
            </span>
            <span
              title={health.cuda ? "CUDA jest dostępna" : "Praca na procesorze"}
            >
              <i className={health.cuda ? "ok" : ""} />
              {health.cuda ? "CUDA" : "CPU"}
              <span className="sr-only">
                {health.cuda ? " dostępna" : " bez CUDA"}
              </span>
            </span>
          </>
        ) : (
          "Łączenie…"
        )}
      </div>
    </footer>
  );
}
