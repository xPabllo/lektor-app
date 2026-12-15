import { AudioLines, CircleHelp, X } from "lucide-react";
import { useRef } from "react";
import type { Health } from "../api/client";

export function Header({ health }: { health?: Health }) {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <header>
      <div className="top">
        <div className="brand">
          <span>
            <AudioLines size={26} strokeWidth={2.6} />
          </span>
          AI Lektor
        </div>
        <div className="health" role="status">
          {health ? (
            <>
              <i className={health.ffmpeg ? "ok" : ""} />
              FFmpeg: {health.ffmpeg ? "tak" : "nie"}
              <b /> CUDA: {health.cuda ? "tak" : "nie"}
            </>
          ) : (
            "Łączenie…"
          )}
        </div>
        <button
          className="help"
          onClick={() => dialog.current?.showModal()}
          aria-label="Pomoc"
        >
          <CircleHelp size={21} />
          <span>Pomoc</span>
        </button>
        <dialog ref={dialog}>
          <button
            className="icon"
            aria-label="Zamknij"
            onClick={() => dialog.current?.close()}
          >
            <X />
          </button>
          <h2>Jak przygotować lektora?</h2>
          <p>
            <strong>Wklej link do filmu na YouTube.</strong> Jeśli napisy są
            dostępne, aplikacja automatycznie przygotuje polskiego lektora
            zsynchronizowanego z filmem. Domyślnie NLLB tłumaczy napisy, a Piper
            czyta je głosem Darkman. Aplikacja nie pobiera obrazu ani dźwięku z
            YouTube.
          </p>
          <p>
            <strong>Wgraj własne nagranie.</strong> Kliknij zdanie, aby poprawić
            transkrypcję. Wybierz język tłumaczenia i głos lektora. Gotową
            ścieżkę możesz pobrać lub odtworzyć z filmem, z którego pochodzi
            nagranie.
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
