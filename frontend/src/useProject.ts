import { useEffect, useState, useRef } from "react";
import {
  api,
  busy,
  json,
  type Job,
  type Health,
  type Segment,
} from "./api/client";

export function useProject() {
  const [health, setHealth] = useState<Health>();
  const [error, setError] = useState("");
  const [connectionError, setConnectionError] = useState("");
  const [id, setId] = useState(
    () => location.hash.slice(1).match(/^[0-9a-f]{32}$/)?.[0] || "",
  );
  const [job, setJob] = useState<Job>();
  const [items, setItems] = useState<Segment[]>([]);
  const [step, setStep] = useState(0);
  const [revision, setRevision] = useState(0);
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(Boolean(id));
  const returnToVoice = useRef(false);
  const base = "/jobs/" + id;
  const pending = busy(job);
  const translated = !!items.length && items.every((s) => s.translated_text);
  const done = translated && items.every((s) => s.tts_file);
  const until = done ? 5 : translated ? 3 : items.length ? 2 : 0;
  useEffect(() => {
    let active = true;
    let retry: number;
    function connect() {
      api<Health>("/health")
        .then((result) => {
          if (active) {
            setConnectionError("");
            setHealth(result);
          }
        })
        .catch((e) => {
          if (active) {
            setConnectionError(e.message);
            retry = window.setTimeout(connect, 1800);
          }
        });
    }
    connect();
    return () => {
      active = false;
      clearTimeout(retry);
    };
  }, []);
  useEffect(() => {
    if (!id) return;
    let disposed = false;
    let timer: number;
    let failures = 0;
    async function poll() {
      try {
        const next = await api<Job>(base);
        if (disposed) return;
        if (busy(next)) {
          failures = 0;
          setJob(next);
          timer = window.setTimeout(poll, 1000);
          return;
        }
        const list = await api<Segment[]>(base + "/segments");
        if (disposed) return;
        setItems(list);
        setJob(next);
        setLoading(false);
        setDirty(false);
        setStep(
          !list.length
            ? 0
            : returnToVoice.current
              ? 3
              : next.stage === "done"
                ? 4
                : next.engine && next.target_lang
                  ? 3
                  : next.target_lang
                    ? 2
                    : 1,
        );
        setError(next.error || "");
        returnToVoice.current = false;
      } catch (e) {
        if (!disposed) {
          if (++failures < 3) {
            timer = window.setTimeout(poll, 1200);
            return;
          }
          setError((e as Error).message);
          setLoading(false);
          setJob(undefined);
        }
      }
    }
    poll();
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [id, base, revision]);
  useEffect(() => {
    if (!dirty) return;
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  function open(next: string) {
    history.replaceState(null, "", location.pathname + "#" + next);
    setId(next);
    setStep(0);
    setItems([]);
    setJob(undefined);
    setError("");
    setLoading(true);
  }
  function change(item: Segment) {
    setItems((current) => current.map((s) => (s.id === item.id ? item : s)));
    setDirty(true);
  }
  async function save() {
    if (!dirty) return items;
    const edits = items.map(({ id, text, translated_text }) => ({
      id,
      text,
      translated_text,
    }));
    const result = await api<Segment[]>(base + "/segments", json(edits, "PUT"));
    setItems(result);
    setDirty(false);
    return result;
  }
  async function perform(action: (saved: Segment[]) => void | Promise<void>) {
    setSaving(true);
    setError("");
    try {
      await action(await save());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }
  function go(to: number) {
    return perform((saved) => {
      setStep(to >= 4 && saved.some((s) => !s.tts_file) ? 3 : to);
      window.scrollTo(0, 0);
    });
  }
  function run(path: string, body: unknown) {
    return perform(async () => {
      await api(base + path, json(body));
      returnToVoice.current = path === "/diarize";
      setLoading(true);
      setJob(undefined);
      setRevision((n) => n + 1);
      window.scrollTo(0, 0);
    });
  }
  return {
    job,
    health,
    items,
    base,
    step,
    until,
    error: connectionError || error,
    setError,
    loading,
    pending,
    saving,
    dirty,
    translated,
    done,
    go,
    open,
    change,
    run,
    perform,
  };
}
