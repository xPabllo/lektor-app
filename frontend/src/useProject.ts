import { useEffect, useState, useRef } from "react";
import { prepareAudio } from "./playbackLevel";
import {
  api,
  busy,
  projectStep,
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
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(Boolean(id));
  const returnToVoice = useRef(false);
  const keepVoice = useRef(false);
  const prepared = useRef<AudioContext | null>(null);
  function takeAudio() {
    const audio = prepared.current;
    prepared.current = null;
    return audio;
  }
  useEffect(
    () => () => {
      void takeAudio()?.close();
    },
    [],
  );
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
    if (!id || !loading) return;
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
        if (next.stage !== "done") void takeAudio()?.close();
        setStep(projectStep(next, list.length, returnToVoice.current));
        setError(next.error || "");
        returnToVoice.current = false;
      } catch (e) {
        if (!disposed) {
          if (++failures < 3) {
            timer = window.setTimeout(poll, 1200);
            return;
          }
          setError((e as Error).message);
          void takeAudio()?.close();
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
  }, [id, base, loading]);
  useEffect(() => {
    if (!dirty) return;
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  function open(next: string, audio: AudioContext | null = null) {
    void takeAudio()?.close();
    prepared.current = audio;
    window.scrollTo(0, 0);
    history.replaceState(null, "", location.pathname + "#" + next);
    returnToVoice.current = false;
    keepVoice.current = false;
    setDirty(false);
    setId(next);
    setStep(0);
    setItems([]);
    setJob(undefined);
    setError("");
    setLoading(true);
  }
  async function cancel() {
    setSaving(true);
    try {
      await api(base + "/cancel", json({}));
      void takeAudio()?.close();
      history.replaceState(null, "", location.pathname);
      setId("");
      setItems([]);
      setJob(undefined);
      setStep(0);
      setError("");
      setLoading(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }
  function change(item: Segment) {
    setItems((current) => current.map((s) => (s.id === item.id ? item : s)));
    setDirty(true);
  }
  function edits() {
    return items.map(({ id, text, translated_text }) => ({
      id,
      text,
      translated_text,
    }));
  }
  async function save() {
    if (!dirty) return { items, base };
    if (job?.stage === "done") {
      const draft = await api<{ job: Job; items: Segment[] }>(
        base + "/draft",
        json(edits()),
      );
      const next = draft.job.job_id;
      history.replaceState(null, "", location.pathname + "#" + next);
      keepVoice.current = true;
      setId(next);
      setJob(draft.job);
      setItems(draft.items);
      setDirty(false);
      return { items: draft.items, base: "/jobs/" + next };
    }
    const result = await api<Segment[]>(
      base + "/segments",
      json(edits(), "PUT"),
    );
    setItems(result);
    setDirty(false);
    return { items: result, base };
  }
  async function perform(
    action: (saved: Segment[], savedBase: string) => void | Promise<void>,
    saveFirst = true,
  ) {
    setSaving(true);
    setError("");
    try {
      const saved = saveFirst ? await save() : { items, base };
      await action(saved.items, saved.base);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }
  function resume(next: string) {
    return perform(() => open(next));
  }
  function renamed(project: string, title: string | null) {
    setJob((current) =>
      current?.job_id === project ? { ...current, title } : current,
    );
  }
  function regenerate(settings: object = {}) {
    return newVersion(
      base + "/regenerate",
      {
        ...settings,
        edits: dirty ? edits() : undefined,
      },
      false,
    );
  }
  function reimport(settings: { source_lang: string; voice: string }) {
    return newVersion(
      "/jobs/youtube",
      {
        video_id: job?.video_id,
        parent_id: job?.job_id,
        source_lang: settings.source_lang || undefined,
        voice: settings.voice,
      },
      true,
    );
  }
  function newVersion(path: string, body: object, saveFirst: boolean) {
    const audio = job?.video_id ? prepareAudio() : null;
    let handedOff = false;
    return perform(async () => {
      const result = await api<{ job_id: string }>(path, json(body));
      open(result.job_id, audio);
      handedOff = true;
    }, saveFirst).finally(() => {
      if (!handedOff) void audio?.close();
    });
  }
  function go(to: number) {
    return perform((saved) => {
      if (to !== 5) void takeAudio()?.close();
      setStep(to >= 4 && saved.some((s) => !s.tts_file) ? 3 : to);
      window.scrollTo(0, 0);
    });
  }
  function run(path: string, body: unknown) {
    return perform(async (_, savedBase) => {
      await api(savedBase + path, json(body));
      returnToVoice.current = path === "/diarize";
      keepVoice.current = returnToVoice.current;
      setLoading(true);
      setJob(undefined);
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
    resume,
    renamed,
    regenerate,
    reimport,
    cancel,
    takeAudio,
    change,
    run,
    perform,
    keepVoice,
  };
}
