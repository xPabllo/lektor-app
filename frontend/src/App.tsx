import { useState, useEffect } from "react";
import { ArrowRight, Save, Check, Download } from "lucide-react";
import { time } from "./api/client";
import { Header } from "./components/Header";
import { Steps } from "./components/Steps";
import { Uploader } from "./components/Uploader";
import { LanguagePicker } from "./components/LanguagePicker";
import { SegmentTable } from "./components/SegmentTable";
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
    open,
    change,
    error,
    setError,
    run,
    perform,
  } = useProject();
  const [target, setTarget] = useState("pl");
  const [provider, setProvider] = useState("");
  useEffect(() => {
    setTarget(job?.target_lang || "pl");
    setProvider(
      health?.providers.find((p) => p === job?.provider) ||
        health?.providers[0] ||
        "",
    );
  }, [job?.target_lang, job?.provider, health]);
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
          step={step}
          until={until}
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
          </section>
        ) : !step || !job ? (
          <Uploader health={health} open={open} />
        ) : (
          <>
            <div className="title">
              <div>
                <h1>{step === 1 ? "Transkrypcja" : "Tłumaczenie"}</h1>
                <p>
                  {job.filename} · {time(job.duration)} ·{" "}
                  {job.source_lang?.toUpperCase()}
                  {job.target_lang && " → " + job.target_lang.toUpperCase()}
                </p>
              </div>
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
            </div>
            <div className="panel">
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
                Kliknij czas, aby odsłuchać fragment. Kliknij tekst, aby go
                poprawić.
              </p>
              <SegmentTable
                items={items}
                base={base}
                change={change}
                disabled={saving}
                translated={!!job.target_lang}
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
          </>
        )}
      </main>
    </>
  );
}
