import logging
import wave
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import TYPE_CHECKING

from ..audio.ffmpeg_utils import encode_voice
from ..config import settings
from .base import PIPER_VOICES

if TYPE_CHECKING:
    from piper_tts import PiperVoice

logger = logging.getLogger("uvicorn.error")
_lock = Lock()


@lru_cache(maxsize=2)
def _load(voice: str, directory: Path) -> "PiperVoice":
    from piper_tts import PiperVoice
    from piper_tts.download_voices import download_voice

    directory.mkdir(parents=True, exist_ok=True)
    model = directory / f"{voice}.onnx"
    config = directory / f"{voice}.onnx.json"
    if not all(path.is_file() and path.stat().st_size for path in (model, config)):
        logger.info("Pobieranie głosu Piper %s…", voice)
        try:
            download_voice(voice, directory)
        except OSError as exc:
            raise ValueError(
                "Nie udało się pobrać głosu Piper. Przy pierwszym użyciu potrzebny jest internet."
            ) from exc
    try:
        return PiperVoice.load(model, config_path=config)
    except Exception as exc:
        raise ValueError("Nie udało się wczytać głosu Piper. Wybierz inny głos.") from exc


class PiperEngine:
    def synthesize_wav(self, text: str, voice: str, output: Path) -> None:
        if voice not in PIPER_VOICES.get(voice[:2], {}):
            raise ValueError("Wybierz głos dostępny w Piper.")
        if not text.strip():
            raise ValueError("Wpisz tekst do przeczytania.")

        output.parent.mkdir(parents=True, exist_ok=True)
        # Preview and background synthesis can request the same new voice concurrently.
        with _lock:
            model = _load(voice, settings.data_dir / "models" / "piper")
            try:
                with wave.open(str(output), "wb") as file:
                    model.synthesize_wav(text, file)
            except Exception as exc:
                raise ValueError("Piper nie odczytał tego zdania. Sprawdź tekst i głos.") from exc

    def synthesize(self, text: str, voice: str, output: Path) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as temp:
            raw = Path(temp) / "speech.wav"
            encoded = Path(temp) / "speech.mp3"
            self.synthesize_wav(text, voice, raw)
            encode_voice(raw, encoded)
            encoded.replace(output)
