import math
import shutil
from pathlib import Path

from pydub import AudioSegment
from pydub.exceptions import CouldntDecodeError

from ..models import Segment
from .ffmpeg_utils import FFMPEG_HINT, encode_voice

# atempo may deliver a few extra milliseconds at a frame boundary.
OVERFLOW_TOLERANCE = 0.02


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
        if path.suffix == ".wav":
            return AudioSegment.from_wav(str(path))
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
    max_tempo: float = 1.15,
    *,
    last_padding: float = 1.0,
    pcm: Path | None = None,
) -> None:
    if not math.isfinite(max_tempo) or max_tempo < 1:
        raise ValueError("Maksymalne tempo nie może być mniejsze niż 1.")
    item = items[index]
    window = slot(items, index, last_padding)
    duration = decode(raw).duration_seconds
    rate = min(max_tempo, duration / window) if duration > window + OVERFLOW_TOLERANCE else 1.0
    if item.last_word_start is not None and rate == 1 and duration >= 2:
        # A short translation can race ahead inside a long sentence. Follow the
        # last spoken word, never the display time (which includes pauses).
        span = min(window - 0.05, item.last_word_start - item.start + 0.25)
        if span > duration + 0.2:
            rate = max(0.90, duration / span)
    if rate != 1 or raw.suffix == ".wav":
        # Keep the whole utterance, even when it runs beyond the next cue.
        encode_voice(raw, output, filters=atempo(rate) if rate != 1 else None, pcm=pcm)
        duration = decode(pcm or output).duration_seconds
    elif raw != output:
        shutil.copyfile(raw, output)
    item.tempo = rate
    item.tts_duration = duration
    item.overflow = duration > window + OVERFLOW_TOLERANCE


def schedule(items: list[Segment], *, last_padding: float = 1.0) -> None:
    """Keep complete lines separate. Available silence absorbs any accumulated delay."""
    cursor = 0.0
    for index, item in enumerate(items):
        # Match pydub's millisecond positions and never round a cue backwards.
        item.playback_start = math.ceil(max(item.start, cursor) * 1000) / 1000
        cursor = item.playback_start + item.tts_duration
        deadline = item.start + slot(items, index, last_padding)
        item.overflow = cursor > deadline + OVERFLOW_TOLERANCE
