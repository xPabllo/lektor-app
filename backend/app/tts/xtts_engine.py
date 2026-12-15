"""Optional XTTS-v2 adapter. Only explicitly configured local models are loaded."""

import textwrap
import wave
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import TYPE_CHECKING

from ..audio.ffmpeg_utils import ffmpeg
from ..config import ROOT, settings

if TYPE_CHECKING:
    from torch import Tensor
    from TTS.tts.models.xtts import Xtts

LANGUAGES = frozenset({"pl", "en", "de", "es", "fr", "it", "cs", "ru", "ja"})
_FILES = ("config.json", "model.pth", "vocab.json")
_lock = Lock()


def available() -> bool:
    folder = settings.xtts_model_dir
    return (
        folder is not None
        and all((ROOT / folder / name).is_file() for name in _FILES)
        and all(find_spec(name) is not None for name in ("TTS", "torch", "torchaudio", "six"))
    )


@lru_cache(maxsize=1)
def _load(folder: Path) -> "Xtts":
    import torch
    from TTS.tts.configs.xtts_config import XttsConfig
    from TTS.tts.models.xtts import Xtts

    config = XttsConfig()
    config.load_json(folder / "config.json")
    model = Xtts(config)
    model.load_checkpoint(config, checkpoint_dir=folder, eval=True)
    return model.to("cuda" if torch.cuda.is_available() else "cpu")


class XttsEngine:
    def __init__(self, reference: Path, lang: str) -> None:
        self.reference = reference
        self.lang = lang
        # Speaker features belong to this job and must never leak to a different recording.
        self._features: tuple[Tensor, Tensor] | None = None

    def _render(self, model: "Xtts", text: str, sample: Path, wav: Path) -> None:
        import numpy as np

        if self._features is None:
            self._features = model.get_conditioning_latents(audio_path=str(sample))
        conditioning, embedding = self._features
        with wave.open(str(wav), "wb") as stream:
            stream.setparams((1, 2, 24_000, 0, "NONE", "not compressed"))
            limit = model.tokenizer.char_limits[self.lang]
            for part in textwrap.wrap(text, width=limit, break_on_hyphens=False):
                result = model.inference(
                    text=part,
                    language=self.lang,
                    gpt_cond_latent=conditioning,
                    speaker_embedding=embedding,
                )
                samples = np.asarray(result["wav"])
                if not samples.size or not np.isfinite(samples).all():
                    raise ValueError("Invalid XTTS output")
                pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
                stream.writeframesraw(pcm.tobytes())

    def synthesize(self, text: str, voice: str, output: Path) -> None:
        if voice != "original" or self.lang not in LANGUAGES:
            raise ValueError("Wybierz język obsługiwany przez XTTS i głos z nagrania.")
        if not text.strip():
            raise ValueError("Wpisz tekst do przeczytania.")
        folder = settings.xtts_model_dir
        if folder is None or not available():
            raise ValueError("Brakuje lokalnego modelu lub pakietów XTTS. Sprawdź docs/XTTS.md.")
        if not self.reference.is_file():
            raise ValueError("Brakuje nagrania źródłowego dla XTTS.")

        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as tmp:
            sample = Path(tmp) / "reference.wav"
            wav = Path(tmp) / "speech.wav"
            encoded = Path(tmp) / "speech.mp3"
            if self._features is None:
                ffmpeg(
                    "-i",
                    self.reference,
                    "-af",
                    "silenceremove=start_periods=1:start_duration=0.1:start_threshold=-45dB:start_silence=0.1",
                    "-t",
                    "10",
                    "-ac",
                    "1",
                    "-ar",
                    "22050",
                    sample,
                )
                with wave.open(str(sample), "rb") as source:
                    if source.getnframes() < 3 * source.getframerate():
                        raise ValueError("XTTS potrzebuje co najmniej 3 sekund wyraźnej mowy.")
            try:
                with _lock:
                    self._render(_load(ROOT / folder), text, sample, wav)
            except (ImportError, OSError, RuntimeError, AssertionError, ValueError, KeyError) as e:
                raise ValueError(
                    "XTTS nie wygenerował głosu. Sprawdź model i zależności w docs/XTTS.md. "
                    "Jeśli błąd dotyczy jednego zdania, skróć tekst."
                ) from e
            ffmpeg("-i", wav, "-c:a", "libmp3lame", "-b:a", "96k", encoded)
            encoded.replace(output)
