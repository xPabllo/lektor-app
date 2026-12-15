import logging
import os
import wave
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from ..models import Segment

if TYPE_CHECKING:
    from faster_whisper import WhisperModel

logger = logging.getLogger("uvicorn.error")
_cpu_only: set[str] = set()


@lru_cache(maxsize=1)
def _preload_cublas() -> object | None:
    """Keep the Windows CUDA runtime from the optional wheel loaded for CTranslate2."""
    if os.name == "nt":
        from ctypes import WinDLL
        from importlib.metadata import PackageNotFoundError, distribution

        try:
            package = distribution("nvidia-cublas-cu12")
            dll = package.locate_file("nvidia/cublas/bin/cublas64_12.dll")
            with os.add_dll_directory(str(dll.parent)):
                return WinDLL(str(dll))
        except (PackageNotFoundError, OSError):
            # System CUDA installations are resolved by CTranslate2 itself.
            pass
    return None


@lru_cache(maxsize=1)
def has_cuda() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except (ImportError, RuntimeError, OSError):
        return False


@lru_cache(maxsize=1)
def _load(model: str, device: str) -> "WhisperModel":
    from faster_whisper import WhisperModel
    from faster_whisper.utils import download_model
    from huggingface_hub.errors import LocalEntryNotFoundError

    logger.info("Whisper %s (%s)", model, device)
    try:
        directory = Path(download_model(model, local_files_only=True))
    except LocalEntryNotFoundError:
        directory = None
    # A previous interrupted download can leave an incomplete snapshot.
    required = ("model.bin", "config.json", "tokenizer.json")
    if not directory or not all((directory / f).is_file() for f in required):
        directory = Path(download_model(model))
    return WhisperModel(
        str(directory), device=device, compute_type="float16" if device == "cuda" else "int8"
    )


def transcribe(
    path: Path, model: str, language: str | None, progress: Callable[[int], None]
) -> tuple[list[Segment], str]:
    # Pass decoded 16 kHz mono PCM directly; no second resampling or PyAV decoding.
    with wave.open(str(path), "rb") as wav:
        pcm = wav.readframes(wav.getnframes())
    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    del pcm
    audio /= 32768

    def recognize(device: str) -> tuple[list[Segment], str]:
        parts, info = _load(model, device).transcribe(
            audio, language=language, word_timestamps=True, vad_filter=True
        )
        result: list[Segment] = []
        last_progress = 0
        for part in parts:
            text = part.text.strip()
            start = max(0.0, part.start)
            end = min(info.duration, part.end)
            if not text or end <= start:
                continue
            result.append(Segment(id=len(result) + 1, start=start, end=end, text=text))
            percent = int(100 * end / info.duration)
            if percent > last_progress:
                progress(percent)
                last_progress = percent
        return result, info.language

    if has_cuda() and model not in _cpu_only:
        _preload_cublas()
        try:
            return recognize("cuda")
        except (RuntimeError, ValueError, OSError) as exc:
            # CTranslate2 may see a GPU but fail while loading CUDA libraries at inference.
            if not any(k in str(exc).lower() for k in ("cuda", "cublas", "cudnn", "float16")):
                raise
            logger.warning("Whisper CUDA unavailable, falling back to CPU: %s", exc)
            _cpu_only.add(model)
            _load.cache_clear()
    return recognize("cpu")
