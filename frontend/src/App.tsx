import { useEffect, useState } from "react";
import {
  api,
  busy,
  time,
  type Job,
  type Health,
  type Segment,
} from "./api/client";
import { Header } from "./components/Header";
import { Steps } from "./components/Steps";
import { Uploader } from "./components/Uploader";

export default function App() {
  const [health, setHealth] = useState<Health>();
  const [error, setError] = useState("");
  const [id, setId] = useState(
    () => location.hash.slice(1).match(/^[0-9a-f]{32}$/)?.[0] || "",
  );
  const [job, setJob] = useState<Job>();
  const [items, setItems] = useState<Segment[]>([]);
  const [step, setStep] = useState(0);
  const base = "/jobs/" + id;
  const pending = busy(job);
  useEffect(() => {
    api<Health>("/health")
      .then(setHealth)
      .catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    if (!id) return;
    let disposed = false;
    let timer: number;
    async function poll() {
      try {
        const next = await api<Job>(base);
        if (disposed) return;
        if (busy(next)) {
          setJob(next);
          timer = window.setTimeout(poll, 1000);
          return;
        }
        const list = await api<Segment[]>(base + "/segments");
        if (disposed) return;
        setItems(list);
        setJob(next);
        setStep(list.length ? 1 : 0);
        setError(next.error || "");
      } catch (e) {
        if (!disposed) setError((e as Error).message);
      }
    }
    poll();
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [id, base]);
  function open(next: string) {
    history.replaceState(null, "", location.pathname + "#" + next);
    setId(next);
    setStep(0);
    setItems([]);
    setJob(undefined);
    setError("");
  }
  return (
    <>
      <Header health={health} />
      <main>
        <Steps
          step={step}
          until={items.length ? 1 : 0}
          go={setStep}
          disabled={pending}
        />
        {(error || health?.message) && (
          <p role="alert">{error || health?.message}</p>
        )}
        {job && pending ? (
          <section className="panel progress" role="status">
            <h2>{job.filename}</h2>
            <p>
              {job.message} {job.progress}%
            </p>
            <progress value={job.progress} max={100} />
          </section>
        ) : !step ? (
          <Uploader health={health} open={open} />
        ) : (
          <>
            <div className="title">
              <h1>Transkrypcja</h1>
            </div>
            <div className="panel">
              <div className="lines">
                {items.map((s) => (
                  <p key={s.id}>
                    {time(s.start)} {s.text}
                  </p>
                ))}
              </div>
              <div className="actions">
                {["original.srt", "transcript.txt"].map((f) => (
                  <a
                    key={f}
                    className="secondary"
                    href={"/api" + base + "/download/" + f}
                  >
                    {f}
                  </a>
                ))}
              </div>
            </div>
          </>
        )}
      </main>
    </>
  );
}
