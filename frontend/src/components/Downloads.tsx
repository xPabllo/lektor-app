import { Youtube, Download, FileMusic, FileText, Captions } from "lucide-react";
import { TrackPlayer } from "./TrackPlayer";
import type { Segment } from "../api/client";

const outputs = [
  ["dub.mp3", "MP3 z lektorem", FileMusic],
  ["mix.mp3", "MP3 z lektorem i oryginałem", FileMusic],
  ["original.srt", "SRT oryginału", Captions],
  ["translated.srt", "SRT tłumaczenia", Captions],
  ["transcript.txt", "Transkrypcja TXT", FileText],
] as const;

export function Downloads({
  base,
  items,
  go,
  linkOnly = false,
}: {
  base: string;
  items: Segment[];
  go: (step: number) => void;
  linkOnly?: boolean;
}) {
  const url = "/api" + base + "/download/";
  const overflow = items.filter((s) => s.overflow).length;
  return (
    <section className="panel downloads">
      <h2>Odsłuchaj lektora</h2>
      <TrackPlayer src={url + "dub.mp3"} />
      {!!overflow && (
        <p role="alert">
          Wypowiedzi wykraczające poza czas napisów: {overflow}. Lektor może
          skończyć później niż oryginał.{" "}
          <button className="link" onClick={() => go(3)}>
            Dostosuj tempo
          </button>
        </p>
      )}
      <div className="outputs">
        {outputs
          .filter(([file]) => !linkOnly || file !== "mix.mp3")
          .map(([file, title, Icon]) => (
            <a
              key={file}
              download={file}
              href={url + file}
              className="secondary"
            >
              <Icon size={20} />
              {title}
              <Download size={18} />
            </a>
          ))}
      </div>
      <div className="actions">
        <button className="secondary" onClick={() => go(3)}>
          Wróć do lektora
        </button>
        <button className="primary" onClick={() => go(5)}>
          <Youtube size={20} />
          Lektor do YouTube
        </button>
      </div>
    </section>
  );
}
