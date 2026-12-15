import math
import shutil
from pathlib import Path

from pydub import AudioSegment
from pydub.exceptions import CouldntDecodeError

from ..models import Segment
from .ffmpeg_utils import FFMPEG_HINT, ffmpeg

MAX_OVERLAP = 0.5


def slot(items: list[Segment], index: int, last_padding: float = 1.0) -> float:
    current = items[index]
    stop = items[index + 1].start if index + 1 < len(items) else current.end + last_padding
    return max(0.001, stop - current.start)


def atempo(rate: float) -> str:
    """Keep each multiplier in the pitch-preserving 0.5–2.0 range."""
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("Tempo mowy musi być dodatnie.")
    filters = []
    while rate > 2:
        filters.append("atempo=2")
        rate /= 2
    while rate < 0.5:
        filters.append("atempo=0.5")
        rate *= 2
    filters.append(f"atempo={rate:.10g}")
    return ",".join(filters)


def decode(path: Path) -> AudioSegment:
    # Measure decoded frames, including pauses but excluding MP3 encoder padding.
    try:
        return AudioSegment.from_file(str(path), format="mp3", codec="mp3float")
    except FileNotFoundError as e:
        if not shutil.which("ffmpeg"):
            raise ValueError(FFMPEG_HINT) from e
        raise ValueError("Brakuje pliku głosu. Wygeneruj lektora ponownie.") from e
    except CouldntDecodeError as e:
        raise ValueError("Nie można odczytać głosu. Wygeneruj segment ponownie.") from e


def fit(
    items: list[Segment],
    index: int,
    raw: Path,
    output: Path,
    max_tempo: float = 1.35,
    *,
    last_padding: float = 1.0,
) -> None:
    if not math.isfinite(max_tempo) or max_tempo < 1:
        raise ValueError("Maksymalne tempo nie może być mniejsze niż 1.")
    item = items[index]
    window = slot(items, index, last_padding)
    duration = decode(raw).duration_seconds
    rate = min(max_tempo, max(1.0, duration / window))
    if rate > 1:
        filters = atempo(rate)
        if duration <= window * max_tempo:
            # atempo may leave a few extra milliseconds at a frame boundary.
            filters += f",atrim=duration={window:.6f}"
        ffmpeg("-i", raw, "-af", filters, "-c:a", "libmp3lame", "-b:a", "96k", output)
        duration = decode(output).duration_seconds
    elif raw != output:
        shutil.copyfile(raw, output)
    item.tempo = rate
    item.tts_duration = duration
    item.overflow = round(duration * 1000) > round(window * 1000)


def schedule(items: list[Segment], *, last_padding: float = 1.0) -> None:
    """Rebuild playback offsets from original timestamps after every edit."""
    delay = 0.0
    for index, item in enumerate(items):
        item.playback_start = item.start + delay
        window = slot(items, index, last_padding)
        # A previous track may have clipped the tail because of a now-edited earlier cue.
        item.overflow = round(item.tts_duration * 1000) > round(window * 1000)
        excess = item.tts_duration - window
        if excess > 0:
            delay += max(0.0, excess - MAX_OVERLAP)
        else:
            # Only unused time repays the accumulated delay.
            delay = max(0.0, delay + excess)
