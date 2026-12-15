import { it, expect, vi } from "vitest";
import { api } from "./client";
it("reports the server detail", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json({ detail: "Nieprawidłowy plik." }, { status: 400 }),
  );
  await expect(api("/jobs")).rejects.toThrow("Nieprawidłowy plik.");
  vi.unstubAllGlobals();
});
