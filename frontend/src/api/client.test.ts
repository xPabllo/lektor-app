import { it, expect, vi } from "vitest";
import { api, busy, projectStep } from "./client";
it("reports the server detail", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json({ detail: "Nieprawidłowy plik." }, { status: 400 }),
  );
  await expect(api("/jobs")).rejects.toThrow("Nieprawidłowy plik.");
  vi.unstubAllGlobals();
});

it("keeps polling from caption import through voice synthesis", () => {
  for (const stage of ["captions", "translating", "synthesizing"])
    expect(busy({ stage })).toBe(true);
  expect(busy({ stage: "done" })).toBe(false);
  expect(busy({ stage: "error" })).toBe(false);
});

it("opens the player for a finished link and downloads for an upload", () => {
  const job = {
    stage: "done",
    video_id: "test-video1",
    engine: "piper",
    target_lang: "pl",
  };
  expect(projectStep(job, 5, false)).toBe(5);
  expect(projectStep({ ...job, video_id: null }, 5, false)).toBe(4);
  expect(projectStep({ ...job, video_id: null }, 5, true)).toBe(3);
});

it("recovers a failed link at the first incomplete step", () => {
  const job = {
    stage: "error",
    video_id: "test-video1",
    engine: null,
    target_lang: null,
  };
  expect(projectStep(job, 0, false)).toBe(0);
  expect(projectStep(job, 4, false)).toBe(2);
  expect(
    projectStep({ ...job, engine: "piper", target_lang: "pl" }, 4, false),
  ).toBe(3);
});
