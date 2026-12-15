import { useState, useEffect, useRef } from "react";
import {
  ArrowRight,
  Save,
  Check,
  Download,
  RotateCw,
  CornerUpLeft,
} from "lucide-react";
import { api, json, time } from "./api/client";
import { SoundField } from "./components/SoundField";
import { Header, StudioStatus } from "./components/Header";
import { Steps } from "./components/Steps";
import { Uploader } from "./components/Uploader";
import { LanguagePicker } from "./components/LanguagePicker";
import { SegmentTable } from "./components/SegmentTable";
import { VoicePicker, type VoiceSettings } from "./components/VoicePicker";
import { YouTubeDub } from "./components/YouTubeDub";
import { Downloads } from "./components/Downloads";
import { useProject } from "./useProject";
import { PlaybackLevel } from "./playbackLevel";

const titles = [
  "Nowy projekt",
  "Transkrypcja",
  "Tłumaczenie",
  "Lektor",
  "Pobierz",
  "Lektor do YouTube",
];
const operations: Record<string, { step: number; title: string }> = {
  captions: { step: 1, title: "Import napisów" },
  transcribing: { step: 1, title: "Transkrypcja" },
  translating: { step: 2, title: "Tłumaczenie" },
  synthesizing: { step: 3, title: "Tworzenie lektora" },
};
export default function App() {
  const level = useRef(0);
  const {
    health,
    job,
    base,
    items,
    step,
    go,
    until,
    pending,
    loading,
    saving,
    dirty,
    translated,
    done,
    open,
    resume,
    renamed,
    regenerate,
    cancel,
    takeAudio,
    change,
    error,
    setError,
    run,
    perform,
    keepVoice,
  } = useProject();
  const [still, setStill] = useState(() => {
    try {
      return localStorage.getItem("lektor-still") === "1";
    } catch {
      return false;
    }
  });
  function toggleMotion(value: boolean) {
    setStill(value);
    try {
      localStorage.setItem("lektor-still", value ? "1" : "0");
    } catch {
      /* Session only. */
    }
  }
  const [target, setTarget] = useState("pl");
  const operation = job && pending ? operations[job.stage] : undefined;
  const activeStep = operation?.step ?? step;
  const [provider, setProvider] = useState("");
  useEffect(() => {
    setTarget(job?.target_lang || "pl");
    setProvider(
      health?.providers.find((p) => p === job?.provider) ||
        health?.providers[0] ||
        "",
    );
  }, [job?.target_lang, job?.provider, health]);
  const [voice, setVoice] = useState<VoiceSettings>({
    engine: "edge-tts",
    voice: "",
    max_tempo: 1.35,
  });
  const {
    job_id,
    engine,
    voice: selectedVoice,
    max_tempo,
    speaker_voices,
    parent_id,
  } = job || {};
  useEffect(() => {
    if (job_id && !pending) {
      if (keepVoice.current) {
        keepVoice.current = false;
        return;
      }
      setVoice({
        engine: engine || "edge-tts",
        voice: selectedVoice || "",
        max_tempo: max_tempo ?? 1.35,
        speaker_voices,
      });
    }
  }, [
    job_id,
    engine,
    selectedVoice,
    max_tempo,
    speaker_voices,
    pending,
    keepVoice,
  ]);
  function translate() {
    if (
      translated &&
      !window.confirm(
        "Nowe tłumaczenie zastąpi dotychczasowe poprawki tłumaczenia i nagrania lektora. Kontynuować?",
      )
    )
      return;
    run("/translate", { target_lang: target, provider });
  }
  const running = loading || pending;
  const start = !running && (!step || !job);
  const pageTitle = running
    ? operation?.title || "Przygotowanie"
    : titles[start ? 0 : step];
  return (
    <PlaybackLevel.Provider value={level}>
      <Header
        still={still}
        setStill={toggleMotion}
        historyProps={{
          currentId: job_id,
          disabled: running || saving,
          onOpen: resume,
          onRename: renamed,
        }}
      >
        <Steps
          step={activeStep}
          until={pending ? activeStep : until}
          go={go}
          disabled={pending || saving || loading}
        />
      </Header>

      <main className={start || running ? "studio" : "workspace"}>
        <div className="masthead">
          <SoundField still={still} busy={running} />
          <div className="title frame">
            <div key={pageTitle}>
              <h1>{pageTitle}</h1>
              {start ? (
                <p>Stwórz lektora z nagrania lub filmu na YouTube.</p>
              ) : (
                job && (
                  <p className="metadata">
                    <span title={job.filename}>
                      {job.title || job.filename}
                    </span>
                    {parent_id && (
                      <span>
                        <button
                          className="version"
                          disabled={saving || running}
                          aria-label={`Wersja ${job.version}. Otwórz wersję źródłową`}
                          title="Otwórz wersję źródłową"
                          onClick={() => resume(parent_id)}
                        >
                          <CornerUpLeft size={14} /> Wersja {job.version}
                        </button>
                      </span>
                    )}
                    {job.duration > 0 && <span>{time(job.duration)}</span>}
                    {job.source_lang && (
                      <span>
                        {job.source_lang.toUpperCase()}
                        {job.target_lang &&
                          " → " + job.target_lang.toUpperCase()}
                      </span>
                    )}
                  </p>
                )
              )}
            </div>
            {!running && !start && step >= 4 && job?.stage === "done" && (
              <div className="version-actions">
                <button
                  className="secondary"
                  disabled={saving}
                  title="Utwórz nową wersję z tym samym tekstem i głosem. Poprzednia pozostanie w historii."
                  onClick={() => regenerate()}
                >
                  <RotateCw size={17} /> Wygeneruj ponownie
                </button>
                {step === 5 && job.video_id && (
                  <button
                    className="secondary"
                    disabled={saving}
                    onClick={() => go(4)}
                  >
                    <Download size={17} /> Pobierz pliki
                  </button>
                )}
              </div>
            )}
            {!running && !start && step < 4 && (
              <button
                className="secondary"
                disabled={saving || !dirty}
                onClick={() => perform(() => {})}
              >
                {dirty ? (
                  <>
                    <Save size={17} /> Zapisz zmiany
                  </>
                ) : (
                  <>
                    <Check size={17} /> Zapisano
                  </>
                )}
              </button>
            )}
          </div>
        </div>
        <div className="frame workarea">
          {(error || health?.message) && (
            <p role="alert">{error || health?.message}</p>
          )}
          {loading || pending ? (
            <section className="panel progress" role="status">
              <div className="progress-info">
                <h2>{job?.message || "Wczytywanie projektu…"}</h2>
                {job && <strong>{job.progress}%</strong>}
              </div>
              <progress
                aria-label="Postęp zadania"
                value={job?.progress}
                max={100}
              />
              {job?.automatic && (
                <div className="actions">
                  <small>
                    Po przygotowaniu lektora otworzy się film. Pierwsze
                    uruchomienie może potrwać dłużej ze względu na pobieranie
                    modeli.
                  </small>
                  <button
                    className="secondary"
                    onClick={cancel}
                    disabled={saving}
                  >
                    Anuluj
                  </button>
                </div>
              )}
            </section>
          ) : !step || !job ? (
            <Uploader
              health={health}
              open={open}
              clearError={() => setError("")}
              retryVideo={job?.error && !items.length ? job.video_id : null}
            />
          ) : (
            <>
              {step === 5 ? (
                <>
                  <YouTubeDub
                    base={base}
                    videoId={job.video_id}
                    takeAudio={takeAudio}
                  />
                  {job.video_id && items.some((s) => s.overflow) && (
                    <p role="alert">
                      Niektóre zdania są dłuższe niż czas w napisach.{" "}
                      <button className="link" onClick={() => go(3)}>
                        Popraw tłumaczenie lub tempo
                      </button>
                    </p>
                  )}
                </>
              ) : step === 4 ? (
                <Downloads
                  base={base}
                  items={items}
                  go={go}
                  linkOnly={!!job.video_id}
                />
              ) : (
                <div className="panel">
                  {step === 3 && (
                    <VoicePicker
                      linkOnly={!!job.video_id}
                      base={base}
                      speakers={[
                        ...new Set(
                          items.flatMap((s) => (s.speaker ? [s.speaker] : [])),
                        ),
                      ]}
                      xtts={!!health?.xtts}
                      diarize={() => run("/diarize", {})}
                      lang={job.target_lang || "pl"}
                      settings={voice}
                      setSettings={setVoice}
                      disabled={saving}
                      onError={setError}
                      repeat={job.stage === "done" || !!job.engine}
                      generate={() =>
                        job.stage === "done"
                          ? regenerate(voice)
                          : run("/tts", voice)
                      }
                    />
                  )}

                  {step === 2 && (
                    <LanguagePicker
                      providers={health?.providers || []}
                      disabled={saving}
                      provider={provider}
                      setProvider={setProvider}
                      target={target}
                      setTarget={setTarget}
                      translate={translate}
                    />
                  )}
                  <p className="hint">
                    {job.video_id
                      ? "Tekst pochodzi z napisów YouTube. Kliknij tekst, aby go poprawić."
                      : "Kliknij czas, aby odsłuchać fragment. Kliknij tekst, aby go poprawić."}
                  </p>
                  <SegmentTable
                    linkOnly={!!job.video_id}
                    items={items}
                    base={base}
                    change={change}
                    disabled={saving}
                    translated={!!job.target_lang}
                    shorten={
                      health?.providers.includes("openai")
                        ? (id) =>
                            perform(async (saved, savedBase) => {
                              const item = saved.find((s) => s.id === id)!;
                              const draft = await api<{
                                translated_text: string;
                              }>(
                                savedBase + "/segments/" + id + "/shorten",
                                json({}),
                              );
                              change({
                                ...item,
                                translated_text: draft.translated_text,
                              });
                            })
                        : undefined
                    }
                    regenerate={
                      step === 3 && job.engine
                        ? (id) => run("/segments/" + id + "/tts", voice)
                        : undefined
                    }
                    onError={setError}
                  />
                  <div className="actions">
                    <div className="links">
                      {[
                        "original.srt",
                        "transcript.txt",
                        ...(translated ? ["translated.srt"] : []),
                      ].map((f, i) => (
                        <a
                          key={f}
                          className="link"
                          href={"/api" + base + "/download/" + f}
                          onClick={(e) => {
                            if (dirty) {
                              e.preventDefault();
                              perform((_, savedBase) => {
                                location.href =
                                  "/api" + savedBase + "/download/" + f;
                              });
                            }
                          }}
                        >
                          <Download size={15} />
                          {["SRT oryginału", "TXT", "SRT tłumaczenia"][i]}
                        </a>
                      ))}
                    </div>
                    {step === 2 && translated && (
                      <button
                        className="primary"
                        disabled={saving}
                        onClick={() => go(3)}
                      >
                        Przejdź do lektora
                        <ArrowRight size={18} />
                      </button>
                    )}
                    {step === 3 && done && (
                      <button
                        className="primary"
                        disabled={saving}
                        onClick={() => go(4)}
                      >
                        Przejdź do pobierania
                        <ArrowRight size={18} />
                      </button>
                    )}
                    {step === 1 && (
                      <button
                        className="primary"
                        disabled={saving}
                        onClick={() => go(2)}
                      >
                        Przejdź do tłumaczenia
                        <ArrowRight size={18} />
                      </button>
                    )}
                  </div>
                </div>
              )}
            </>
          )}
          {!start && <StudioStatus health={health} />}
        </div>
      </main>
    </PlaybackLevel.Provider>
  );
}
