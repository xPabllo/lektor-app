const hosts = new Set([
  "youtube.com",
  "www.youtube.com",
  "m.youtube.com",
  "music.youtube.com",
]);

export function youtubeId(input: string): string | null {
  const raw = input.trim();
  if (!raw || /[\s\\]/.test(raw)) return null;
  let url: URL;
  try {
    url = new URL(/^https?:\/\//i.test(raw) ? raw : "https://" + raw);
  } catch {
    return null;
  }
  if (url.username || url.password || url.port) return null;
  const path = url.pathname.replace(/\/$/, "");
  let id: string | null;
  if (url.hostname === "youtu.be") {
    id = path.slice(1);
  } else if (hosts.has(url.hostname)) {
    if (path === "/watch") {
      if (url.searchParams.getAll("v").length !== 1) return null;
      id = url.searchParams.get("v");
    } else {
      id = /^\/(?:shorts|embed)\/([^/]+)$/.exec(path)?.[1] ?? null;
    }
  } else {
    return null;
  }
  return id && /^[A-Za-z0-9_-]{11}$/.test(id) ? id : null;
}
