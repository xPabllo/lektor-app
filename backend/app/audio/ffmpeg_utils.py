import logging
import subprocess
import wave
from pathlib import Path

logger = logging.getLogger("uvicorn.error")
VOICE_RATE = 24_000
FFMPEG_HINT = (
    "Brak FFmpeg. W Windows uruchom winget install Gyan.FFmpeg i otwórz terminal ponownie."
)


def ffmpeg(*args: str | Path) -> None:
    try:
        subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-v", "error", *args],
            check=True,
            capture_output=True,
            timeout=3600,
        )
    except FileNotFoundError as e:
        raise ValueError(FFMPEG_HINT) from e
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        logger.warning("FFmpeg: %s", str(e.stderr)[:500])
        raise ValueError(
            "Nie udało się przetworzyć dźwięku. Sprawdź, czy plik jest poprawnym nagraniem audio."
        ) from e


def encode_voice(
    source: Path,
    destination: Path,
    *,
    filters: str | None = None,
    pcm: Path | None = None,
) -> None:
    """Split the filtered signal before MP3 compression when a mix is needed."""
    chain = f"{filters}," if filters else ""
    chain += f"aresample={VOICE_RATE}"
    outputs: list[str | Path] = []
    if pcm is not None:
        chain += ",asplit[pcm][voice]"
        outputs = ["-map", "[pcm]", "-c:a", "pcm_s16le", pcm, "-map", "[voice]"]
    ffmpeg(
        "-i",
        source,
        "-filter_complex",
        chain,
        *outputs,
        "-c:a",
        "libmp3lame",
        "-b:a",
        "128k",
        destination,
    )


def normalize(source: Path, destination: Path) -> float:
    ffmpeg(
        "-protocol_whitelist",
        "file,pipe",
        "-f",
        {".mp3": "mp3", ".ogg": "ogg", ".m4a": "mov", ".wav": "wav"}[source.suffix],
        "-i",
        source,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        destination,
    )
    with wave.open(str(destination), "rb") as wav:
        return wav.getnframes() / wav.getframerate()
