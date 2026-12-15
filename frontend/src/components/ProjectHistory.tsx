import { useEffect, useRef, useState } from "react";
import {
  AudioLines,
  ChevronLeft,
  ChevronRight,
  Download,
  History,
  Pencil,
  Search,
  SearchX,
  X,
  Youtube,
} from "lucide-react";
import {
  api,
  busy,
  json,
  time,
  type HistoryEntry,
  type HistoryPage,
} from "../api/client";
import "./ProjectHistory.css";

interface Props {
  currentId?: string;
  disabled: boolean;
  onOpen: (id: string) => void;
  onRename?: (id: string, title: string | null) => void;
}

const sources = { all: "Wszystkie", audio: "Audio", youtube: "YouTube" };
const pageSize = 20;
const date = new Intl.DateTimeFormat("pl-PL", {
  dateStyle: "short",
  timeStyle: "short",
});
const stages: Record<string, string> = {
  uploaded: "W kolejce",
  captions: "Odczyt napisów",
  transcribing: "Transkrypcja",
  transcribed: "Tekst gotowy",
  translating: "Tłumaczenie",
  translated: "Tłumaczenie gotowe",
  synthesizing: "Synteza mowy",
  done: "Lektor gotowy",
  error: "Błąd",
};

function Rename({
  item,
  cancel,
  saved,
}: {
  item: HistoryEntry;
  cancel: () => void;
  saved: (title: string | null) => void;
}) {
  const [name, setName] = useState(item.title || item.filename);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    input.current?.select();
  }, []);

  async function save(title: string | null) {
    if (saving) return;
    if (title !== null && (!title || title.length > 100)) {
      setError("Nazwa musi mieć od 1 do 100 znaków.");
      input.current?.focus();
      return;
    }
    setSaving(true);
    setError("");
    try {
      await api("/history/" + item.job_id, json({ title }, "PUT"));
      saved(title);
    } catch (e) {
      setSaving(false);
      setError((e as Error).message);
    }
  }

  return (
    <form
      className="history-rename"
      onSubmit={(e) => {
        e.preventDefault();
        void save(name.trim());
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape" && !saving) {
          e.preventDefault();
          e.stopPropagation();
          cancel();
        }
      }}
    >
      <label>
        Nazwa projektu
        <input
          ref={input}
          value={name}
          onChange={(e) => setName(e.target.value)}
          disabled={saving}
          maxLength={100}
          autoComplete="off"
        />
      </label>
      {error && <div role="alert">{error}</div>}
      <div className="history-rename-actions">
        {item.title && (
          <button
            className="link"
            type="button"
            disabled={saving}
            title={item.filename}
            onClick={() => void save(null)}
          >
            Przywróć nazwę
          </button>
        )}
        <button type="button" disabled={saving} onClick={cancel}>
          Anuluj
        </button>
        <button className="primary" disabled={saving}>
          {saving ? "Zapisywanie…" : "Zapisz"}
        </button>
      </div>
    </form>
  );
}

function HistoryList({
  currentId,
  disabled,
  onOpen,
  onRename,
  close,
}: Props & { close: () => void }) {
  const [query, setQuery] = useState("");
  const [source, setSource] = useState("all");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState<HistoryPage>();
  const [error, setError] = useState("");
  const [editing, setEditing] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const previous = useRef("");
  const filtered = Boolean(query.trim()) || source !== "all";

  useEffect(() => {
    search.current?.focus();
  }, []);

  useEffect(() => {
    const request = new AbortController();
    const params = new URLSearchParams({
      q: query.trim(),
      source,
      limit: String(pageSize),
      offset: String(offset),
    });
    setError("");
    setPage(undefined);
    setEditing("");
    const timer = window.setTimeout(
      async () => {
        previous.current = query;
        try {
          const result = await api<HistoryPage>("/history?" + params, {
            signal: request.signal,
          });
          if (request.signal.aborted) return;
          if (!result.items.length && offset > 0) setOffset(0);
          else setPage(result);
        } catch (e) {
          if (!request.signal.aborted) setError((e as Error).message);
        }
      },
      query && query !== previous.current ? 250 : 0,
    );
    return () => {
      window.clearTimeout(timer);
      request.abort();
    };
  }, [query, source, offset, revision]);

  function reset() {
    setQuery("");
    setSource("all");
    setOffset(0);
    search.current?.focus();
  }

  function move(next: number) {
    setOffset(next);
    list.current?.focus();
  }

  return (
    <div className="history-body">
      <div className="history-head">
        <div className="history-title">
          <h2 id="history-title">Historia projektów</h2>
          <button
            type="button"
            className="history-action"
            onClick={close}
            aria-label="Zamknij historię"
          >
            <X size={21} />
          </button>
        </div>
        <div className="history-search">
          <Search size={18} aria-hidden="true" />
          <input
            ref={search}
            type="search"
            value={query}
            aria-label="Szukaj w historii"
            placeholder="Nazwa, ID filmu lub kod projektu"
            maxLength={255}
            autoComplete="off"
            onChange={(e) => {
              setQuery(e.target.value);
              setOffset(0);
            }}
          />
          {query && (
            <button
              type="button"
              className="history-action"
              aria-label="Wyczyść wyszukiwanie"
              onClick={() => {
                setQuery("");
                setOffset(0);
                search.current?.focus();
              }}
            >
              <X size={16} />
            </button>
          )}
        </div>
        <div
          className="history-filters"
          role="group"
          aria-label="Źródło nagrania"
        >
          {Object.entries(sources).map(([key, label]) => (
            <button
              key={key}
              type="button"
              aria-pressed={key === source}
              onClick={() => {
                setSource(key);
                setOffset(0);
              }}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <div
        ref={list}
        className="history-results"
        tabIndex={-1}
        role="region"
        aria-label="Projekty"
        aria-busy={!page && !error}
      >
        {error ? (
          <div role="alert">
            {error}{" "}
            <button
              type="button"
              className="link"
              onClick={() => setRevision((n) => n + 1)}
            >
              Spróbuj ponownie
            </button>
          </div>
        ) : !page ? (
          <div className="history-notice" role="status">
            Wczytywanie historii…
          </div>
        ) : !page.items.length ? (
          <div className="history-notice" role="status">
            {filtered ? <SearchX size={32} /> : <History size={32} />}
            <h3>{filtered ? "Brak wyników" : "Historia jest pusta"}</h3>
            <p>
              {filtered
                ? "Zmień zapytanie lub wybierz inne źródło."
                : "Po dodaniu nagrania lub linku do filmu znajdziesz tutaj swoje projekty."}
            </p>
            {filtered && (
              <button type="button" className="link" onClick={reset}>
                Wyczyść filtry
              </button>
            )}
          </div>
        ) : (
          <ul>
            {page.items.map((item) => {
              const { job_id: id, video_id: video, stage } = item;
              const name = item.title || item.filename;
              const active = id === currentId;
              const Icon = video ? Youtube : AudioLines;
              return (
                <li key={id} className={active ? "history-active" : undefined}>
                  {editing === id ? (
                    <Rename
                      item={item}
                      cancel={() => {
                        setEditing("");
                        requestAnimationFrame(() =>
                          list.current
                            ?.querySelector<HTMLButtonElement>(
                              "[data-edit='" + CSS.escape(id) + "']",
                            )
                            ?.focus(),
                        );
                      }}
                      saved={(title) => {
                        onRename?.(id, title);
                        setEditing("");
                        setRevision((n) => n + 1);
                        search.current?.focus();
                      }}
                    />
                  ) : (
                    <>
                      <button
                        className="history-open"
                        type="button"
                        disabled={disabled}
                        aria-current={active ? "true" : undefined}
                        title={
                          item.title ? item.title + " · " + item.filename : name
                        }
                        onClick={() => {
                          close();
                          onOpen(id);
                        }}
                      >
                        <span className="history-source" aria-hidden="true">
                          <Icon size={20} />
                        </span>
                        <span className="history-description">
                          <strong>
                            <span className="sr-only">Otwórz </span>
                            {name}
                          </strong>
                          <span className="history-meta">
                            <span>{video ? "YouTube" : "Audio"}</span>
                            {item.duration > 0 && (
                              <span>{time(item.duration)}</span>
                            )}
                            <span>Wersja {item.version}</span>
                          </span>
                          <span className="history-meta">
                            <time dateTime={item.updated_at}>
                              {date.format(new Date(item.updated_at))}
                            </time>
                            <span className="history-status" data-stage={stage}>
                              {stages[stage] || "W toku"}
                              {busy(item) && ` ${item.progress}%`}
                            </span>
                            {active && <b>Otwarty</b>}
                          </span>
                        </span>
                      </button>
                      <div className="history-tools">
                        <button
                          type="button"
                          className="history-action"
                          aria-label={"Zmień nazwę projektu " + name}
                          title="Zmień nazwę"
                          disabled={disabled}
                          data-edit={id}
                          onClick={() => setEditing(id)}
                        >
                          <Pencil size={16} />
                        </button>
                        {item.has_audio && (
                          <a
                            className="history-action"
                            download="dub.mp3"
                            href={`/api/jobs/${id}/download/dub.mp3`}
                            aria-label={"Pobierz MP3 z lektorem " + name}
                            title="Pobierz MP3 z lektorem"
                          >
                            <Download size={18} />
                          </a>
                        )}
                      </div>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
      {page && page.total > 0 && (
        <div className="history-pages">
          <span role="status">
            Projekty {offset + 1}–{offset + page.items.length} z {page.total}
          </span>
          {page.total > pageSize && (
            <>
              <button
                type="button"
                className="history-action"
                aria-label="Poprzednia strona"
                disabled={!offset}
                onClick={() => move(offset - pageSize)}
              >
                <ChevronLeft size={19} />
              </button>
              <button
                type="button"
                className="history-action"
                aria-label="Następna strona"
                disabled={offset + pageSize >= page.total}
                onClick={() => move(offset + pageSize)}
              >
                <ChevronRight size={19} />
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

export function ProjectHistory(props: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const close = () => dialog.current?.close();
  return (
    <>
      <button
        className="history-trigger"
        type="button"
        aria-label="Historia"
        title="Historia"
        disabled={props.disabled}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => {
          setOpen(true);
          dialog.current?.showModal();
        }}
      >
        <History size={19} />
        <span>Historia</span>
      </button>
      <dialog
        ref={dialog}
        className="history-drawer"
        aria-labelledby="history-title"
        onClick={(e) => {
          if (e.target === e.currentTarget) close();
        }}
        onClose={() => setOpen(false)}
      >
        {open && <HistoryList {...props} close={close} />}
      </dialog>
    </>
  );
}
