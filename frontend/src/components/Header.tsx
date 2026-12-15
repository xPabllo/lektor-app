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
            Wgraj własne nagranie. Sprawdź rozpoznany tekst i popraw go,
            klikając zdanie. Wybierz język tłumaczenia, a następnie głos
            lektora.
          </p>
          <p>
            Gotową ścieżkę możesz pobrać lub odtworzyć z filmem w YouTube. Użyj
            nagrania z tej samej wersji filmu.
          </p>
          <p>
            Modele lokalne wymagają pobrania przy pierwszym użyciu. Jeśli chcesz
            pracować offline, wybierz NLLB i Piper.
          </p>
        </dialog>
      </div>
    </header>
  );
}
