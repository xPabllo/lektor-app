export interface YTPlayer {
  getCurrentTime(): number;
  setVolume(value: number): void;
  getPlayerState(): number;
  getPlaybackRate(): number;
  destroy(): void;
  playVideo(): void;
  pauseVideo(): void;
  seekTo(seconds: number, allowSeekAhead: boolean): void;
}

interface PlayerOptions {
  videoId: string;
  width: string;
  height: string;
  playerVars: { origin: string; playsinline: number; enablejsapi: number };
  events: {
    onReady(event: { target: YTPlayer }): void;
    onStateChange(event: { data: number }): void;
    onError(event: { data: number }): void;
    onAutoplayBlocked(): void;
  };
}

type PlayerConstructor = new (
  element: HTMLElement,
  options: PlayerOptions,
) => YTPlayer;

declare global {
  interface Window {
    YT?: { Player?: PlayerConstructor };
    onYouTubeIframeAPIReady?: () => void;
  }
}

let loading: Promise<PlayerConstructor> | undefined;

function loadAPI(): Promise<PlayerConstructor> {
  if (window.YT?.Player) return Promise.resolve(window.YT.Player);
  if (loading) return loading;
  loading = new Promise<PlayerConstructor>((resolve, reject) => {
    const script = document.createElement("script");
    const previous = window.onYouTubeIframeAPIReady;
    const timeout = window.setTimeout(failed, 15000);
    function clean() {
      window.clearTimeout(timeout);
      script.onerror = null;
      window.onYouTubeIframeAPIReady = previous;
    }
    function failed() {
      clean();
      script.remove();
      loading = undefined;
      reject(
        new Error(
          "Nie udało się połączyć z YouTube. Sprawdź dostęp do internetu i spróbuj ponownie.",
        ),
      );
    }
    window.onYouTubeIframeAPIReady = () => {
      const Player = window.YT?.Player;
      if (!Player) return failed();
      clean();
      resolve(Player);
      previous?.();
    };
    script.src = "https://www.youtube.com/iframe_api";
    script.async = true;
    script.onerror = failed;
    document.head.append(script);
  });
  return loading;
}

function playerError(code: number): string {
  switch (code) {
    case 2:
      return "Nieprawidłowy identyfikator filmu. Sprawdź link do YouTube.";
    case 100:
      return "Film jest prywatny lub został usunięty. Wybierz inny film.";
    case 101:
    case 150:
      return "Autor filmu wyłączył odtwarzanie poza YouTube. Wybierz inny film.";
    case 153:
      return "YouTube nie rozpoznał strony. Sprawdź, czy przeglądarka nie blokuje nagłówka Referer.";
    default:
      return `YouTube nie może odtworzyć filmu (kod ${code}). Spróbuj ponownie lub wybierz inny film.`;
  }
}

export async function createPlayer(
  mount: HTMLElement,
  id: string,
  onState: (state: number) => void,
  onError: (message: string) => void,
  onAutoplayBlocked: () => void = () => {},
  signal?: AbortSignal,
): Promise<YTPlayer> {
  if (!/^[A-Za-z0-9_-]{11}$/.test(id)) throw new Error(playerError(2));
  // YouTube replaces its target with an iframe. React retains the outer element.
  const target = document.createElement("div");
  mount.replaceChildren(target);
  const Player = await loadAPI();
  if (
    signal?.aborted ||
    target.parentElement !== mount ||
    !target.isConnected
  ) {
    throw new Error("Anulowano ładowanie filmu.");
  }
  return new Promise<YTPlayer>((resolve, reject) => {
    let player: YTPlayer | undefined;
    let ready = false;
    let failed = false;
    const timeout = window.setTimeout(() => {
      fail(
        "Odtwarzacz YouTube nie odpowiada. Sprawdź połączenie i spróbuj ponownie.",
      );
    }, 20000);
    function cancel() {
      fail("Anulowano ładowanie filmu.");
    }
    function clearPending() {
      window.clearTimeout(timeout);
      signal?.removeEventListener("abort", cancel);
    }
    function fail(message: string) {
      if (failed || ready) return;
      failed = true;
      clearPending();
      reject(new Error(message));
      player?.destroy();
    }
    signal?.addEventListener("abort", cancel, { once: true });
    try {
      player = new Player(target, {
        videoId: id,
        width: "100%",
        height: "100%",
        playerVars: {
          origin: window.location.origin,
          playsinline: 1,
          enablejsapi: 1,
        },
        events: {
          onReady({ target }) {
            if (failed) return;
            clearPending();
            ready = true;
            resolve(target);
          },
          onStateChange({ data }) {
            if (!failed && !signal?.aborted) onState(data);
          },
          onAutoplayBlocked() {
            if (!failed && !signal?.aborted) onAutoplayBlocked();
          },
          onError({ data }) {
            if (signal?.aborted) return;
            if (ready) onError(playerError(data));
            else fail(playerError(data));
          },
        },
      });
    } catch {
      fail("Nie udało się uruchomić odtwarzacza YouTube. Spróbuj ponownie.");
    }
  });
}
