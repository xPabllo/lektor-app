from pathlib import Path
from tempfile import TemporaryDirectory

from .base import EDGE_VOICES, PIPER_VOICES


class EdgeTTSEngine:
    def synthesize(self, text: str, voice: str, output: Path) -> None:
        import edge_tts

        lang = voice[:2]
        if voice not in EDGE_VOICES.get(lang, {}):
            raise ValueError("Wybierz głos dostępny w Edge TTS.")
        if not text.strip():
            raise ValueError("Wpisz tekst do przeczytania.")

        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as temp:
            path = Path(temp) / "speech.mp3"
            try:
                edge_tts.Communicate(text, voice).save_sync(str(path))
                if not path.stat().st_size:
                    raise OSError("Empty response")
            except Exception as exc:
                hint = " Możesz też wybrać lokalny silnik Piper." if lang in PIPER_VOICES else ""
                raise ValueError(
                    "Edge TTS nie zwrócił dźwięku. Sprawdź połączenie z internetem." + hint
                ) from exc
            path.replace(output)
