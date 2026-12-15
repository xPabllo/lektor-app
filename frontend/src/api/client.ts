export interface Health {
  ffmpeg: boolean;
  cuda: boolean;
  message: string | null;
  whisper_model: string;
}
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch("/api" + path, init);
  } catch {
    throw new Error(
      "Brak połączenia z serwerem. Sprawdź, czy aplikacja jest uruchomiona.",
    );
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : "Serwer nie odpowiada. Spróbuj ponownie.",
    );
  }
  return response.json();
}
