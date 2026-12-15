import math
import wave
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from pydub import AudioSegment

from ..models import Segment
from .ffmpeg_utils import ffmpeg
from .timing import decode

SAMPLE_RATE = 24_000
BLOCK_MS = 30_000


def _start_ms(item: Segment) -> int:
    return math.ceil(1000 * max(item.start, item.playback_start or 0))


def _blocks(items: list[Segment], root: Path, length: int) -> Iterator[AudioSegment]:
    # Overlay copies its entire base track. Limit copies to one block at a time.
    index = 0
    active: list[tuple[int, AudioSegment]] = []
    for left in range(0, length, BLOCK_MS):
        right = min(length, left + BLOCK_MS)
        block = AudioSegment.silent(duration=right - left, frame_rate=SAMPLE_RATE)
        while index < len(items) and _start_ms(items[index]) < right:
            item = items[index]
            if not item.tts_file:
                raise ValueError(f"Wygeneruj brakujący głos w segmencie {item.id}.")
            voice = decode(root / item.tts_file).set_channels(1).set_frame_rate(SAMPLE_RATE)
            # Leave headroom for two overlapping voices before loudness normalization.
            active.append((_start_ms(item), voice.apply_gain(-6.1)))
            index += 1
        for start, voice in active:
            block = block.overlay(voice[max(0, left - start) :], position=max(0, start - left))
        active = [(start, voice) for start, voice in active if start + len(voice) > right]
        yield block


def mix(items: list[Segment], root: Path, duration: float, destination: Path) -> None:
    original_ms = round(duration * 1000)
    length = original_ms
    for item in items:
        end = _start_ms(item) + math.ceil(item.tts_duration * 1000)
        # Preserve the last words where possible, reserving 100 ms for MP3 framing.
        length = max(length, min(end, original_ms + 900))
        if end > original_ms + 900:
            item.overflow = True

    with TemporaryDirectory(dir=destination.parent) as temp:
        pcm = Path(temp) / "track.wav"
        with wave.open(str(pcm), "wb") as track:
            track.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            for block in _blocks(items, root, length):
                track.writeframesraw(block.raw_data)
        ffmpeg(
            "-i",
            pcm,
            "-af",
            "loudnorm=I=-16:LRA=11:TP=-1.5",
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "96k",
            destination,
        )


def with_original(source: Path, dub: Path, output: Path) -> None:
    """Preserve the source channels and keep the original at 25% amplitude."""
    ffmpeg(
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        source,
        "-i",
        dub,
        "-filter_complex",
        "[0:a:0]volume=0.25[bed];[bed][1:a:0]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.96:latency=1[mix]",
        "-map",
        "[mix]",
        "-ar",
        "44100",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "160k",
        output,
    )
