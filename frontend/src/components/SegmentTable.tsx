import { Play, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { time, type Segment } from "../api/client";
import "./SegmentTable.css";

type Props = {
  items: Segment[];
  base: string;
  change: (item: Segment) => void;
  disabled: boolean;
  translated: boolean;
  linkOnly?: boolean;
  regenerate?: (id: number) => void;
  shorten?: (id: number) => void;
  onError: (message: string) => void;
};

function Editor({
  item,
  field,
  change,
  disabled,
}: Pick<Props, "change" | "disabled"> & {
  item: Segment;
  field: "text" | "translated_text";
}) {
  const label = field === "text" ? "Oryginał" : "Tłumaczenie";
  return (
    <label className="segment-editor">
      <span>{label}</span>
      <div>
        {/* The mirror follows wrapped lines, font loading and viewport changes. */}
        <span aria-hidden="true">{item[field]} </span>
        <textarea
          rows={1}
          aria-label={`${label}, segment ${item.id}`}
          disabled={disabled}
          value={item[field]}
          onChange={(event) => change({ ...item, [field]: event.target.value })}
        />
      </div>
    </label>
  );
}

export function SegmentTable({
  items,
  base,
  change,
  disabled,
  translated,
  onError,
  regenerate,
  shorten,
  linkOnly = false,
}: Props) {
  const audio = useRef<HTMLAudioElement>(null);
  const [active, setActive] = useState<Segment | null>(null);

  useEffect(() => {
    const player = audio.current;
    setActive(null);
    return () => player?.pause();
  }, [base, linkOnly]);

  useEffect(() => {
    const player = audio.current;
    if (!player || !active) return;
    const stopAtEnd = () => {
      if (player.currentTime >= active.end || player.ended) {
        player.pause();
        setActive(null);
      }
    };
    const timer = window.setInterval(stopAtEnd, 25);
    player.addEventListener("timeupdate", stopAtEnd);
    return () => {
      window.clearInterval(timer);
      player.removeEventListener("timeupdate", stopAtEnd);
    };
  }, [active]);

  async function toggle(item: Segment) {
    const player = audio.current;
    if (!player) return;
    player.pause();
    if (item.id === active?.id) {
      setActive(null);
      return;
    }
    setActive(item);
    try {
      player.currentTime = item.start;
      await player.play();
    } catch (error) {
      // Changing clips or leaving the table can cancel a pending play request.
      if (error instanceof DOMException && error.name === "AbortError") return;
      setActive(null);
      onError("Nie udało się odtworzyć fragmentu. Sprawdź dostęp do nagrania.");
    }
  }

  return (
    <>
      {!linkOnly && (
        <audio ref={audio} preload="metadata" src={`/api${base}/source`} />
      )}
      <table className="segment-table" aria-label="Segmenty nagrania">
        <thead>
          <tr>
            <th scope="col">Czas</th>
            <th scope="col">Oryginał</th>
            <th scope="col">Tłumaczenie</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const playing = !linkOnly && active?.id === item.id;
            const interval = `${time(item.start)} – ${time(item.end)}`;
            const action = playing ? "Zatrzymaj" : "Odtwórz";
            const Icon = playing ? Square : Play;
            return (
              <tr
                key={item.id}
                className={
                  item.overflow
                    ? "overlong"
                    : playing
                      ? "segment-playing"
                      : undefined
                }
              >
                <th scope="row">
                  {linkOnly ? (
                    <span className="segment-timestamp" title={interval}>
                      {time(item.start)}
                    </span>
                  ) : (
                    <button
                      type="button"
                      className="segment-time"
                      disabled={disabled}
                      title={interval}
                      aria-label={`${action} segment ${item.id} od ${time(item.start)}`}
                      onClick={() => toggle(item)}
                    >
                      <Icon size={13} fill="currentColor" />
                      {time(item.start)}
                    </button>
                  )}
                  {!linkOnly && item.speaker && (
                    <small className="speaker">Mówca {item.speaker}</small>
                  )}
                </th>
                <td>
                  <Editor
                    field="text"
                    item={item}
                    change={change}
                    disabled={disabled}
                  />
                </td>
                <td>
                  {translated ? (
                    <Editor
                      field="translated_text"
                      item={item}
                      change={change}
                      disabled={disabled}
                    />
                  ) : (
                    <span className="segment-empty">—</span>
                  )}
                  {item.overflow && (
                    <p className="warning">
                      Zdanie za długie, skróć tłumaczenie.
                    </p>
                  )}
                  {regenerate && (
                    <button
                      className="link regenerate"
                      disabled={disabled}
                      onClick={() => regenerate(item.id)}
                    >
                      Regeneruj
                    </button>
                  )}
                  {shorten && item.translated_text && (
                    <button
                      className="link regenerate"
                      disabled={disabled}
                      onClick={() => shorten(item.id)}
                    >
                      Skróć tłumaczenie
                    </button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </>
  );
}
