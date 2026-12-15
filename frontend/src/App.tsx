import { useState, useEffect, useRef } from "react";
import { ArrowRight, Save, Check, Download } from "lucide-react";
import { api, json, time } from "./api/client";
import { Header } from "./components/Header";
import { Steps } from "./components/Steps";
import { Uploader } from "./components/Uploader";
import { LanguagePicker } from "./components/LanguagePicker";
import { SegmentTable } from "./components/SegmentTable";
import { VoicePicker, type VoiceSettings } from "./components/VoicePicker";
import { YouTubeDub } from "./components/YouTubeDub";
import { Downloads } from "./components/Downloads";
import { useProject } from "./useProject";

export default function App() {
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
    cancel,
    takeAudio,
    change,
    error,
    setError,
    run,
    perform,
  } = useProject();
  const [target, setTarget] = useState("pl");
  const activeStep = job?.automatic
    ? job.stage === "synthesizing"
      ? 3
      : job.stage === "translating"
        ? 2
        : 1
    : step;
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
  const keepVoice = useRef(false);
  useEffect(() => {
    if (job && !pending) {
      if (keepVoice.current) {
        keepVoice.current = false;
        return;
      }
      setVoice({
        engine: job.engine || "edge-tts",
        voice: job.voice || "",
        max_tempo: job.max_tempo,
        speaker_voices: job.speaker_voices,
      });
    }
  }, [job, pending]);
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
  return (
    <>
      <Header health={health} />
      <main>
        <Steps
          step={activeStep}
          until={job?.automatic ? activeStep : until}
          go={go}
          disabled={pending || saving || loading}
        />
        {(error || health?.message) && (
          <p role="alert">{error || health?.message}</p>
        )}
        {loading || pending ? (
          <section className="panel progress" role="status">
            <h2>{job?.filename || "Wczytywanie projektu…"}</h2>
            <p>
              {job?.message} {job && job.progress + "%"}
            </p>
            <progress value={job?.progress} max={100} />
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
            <div className="title">
              <div>
                <h1>
                  {
                    [
                      "",
                      "Transkrypcja",
                      "Tłumaczenie",
                      "Lektor",
                      "Pobierz",
                      "Lektor do YouTube",
                    ][step]
                  }
                </h1>
                <p>
                  {job.filename} · {time(job.duration)} ·{" "}
                  {job.source_lang?.toUpperCase()}
                  {job.target_lang && " → " + job.target_lang.toUpperCase()}
                </p>
              </div>
              {step === 5 && job.video_id && (
                <button className="secondary" onClick={() => go(4)}>
                  <Download size={17} /> Pobierz pliki
                </button>
              )}
              {step < 4 && (
                <button
                  className="secondary"
                  disabled={saving || !dirty}
                  onClick={() => perform(() => {})}
                >
                  {dirty ? (
                    <>
                      <Save size={17} />
                      Zapisz zmiany
                    </>
                  ) : (
                    <>
                      <Check size={17} />
                      Zapisano
                    </>
                  )}
                </button>
              )}
            </div>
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
                    diarize={() => {
                      keepVoice.current = true;
                      run("/diarize", {});
                    }}
                    lang={job.target_lang || "pl"}
                    settings={voice}
                    setSettings={setVoice}
                    disabled={saving}
                    onError={setError}
                    generate={() => run("/tts", voice)}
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
                          perform(async (saved) => {
                            const item = saved.find((s) => s.id === id)!;
                            const draft = await api<{
                              translated_text: string;
                            }>(base + "/segments/" + id + "/shorten", json({}));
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
                            perform(() => {
                              location.href = "/api" + base + "/download/" + f;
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
      </main>
    </>
  );
}
