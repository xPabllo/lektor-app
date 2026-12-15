import math
import wave
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from pydub import AudioSegment

from ..models import Segment
from .ffmpeg_utils import VOICE_RATE, encode_voice, ffmpeg
from .timing import decode

BLOCK_MS = 30_000


def _start_ms(item: Segment) -> int:
    return max(math.ceil(item.start * 1000), round((item.playback_start or 0) * 1000))


def _blocks(items: list[Segment], root: Path, length: int) -> Iterator[AudioSegment]:
    # Overlay copies its entire base track. Limit copies to one block at a time.
    index = 0
    active: list[tuple[int, AudioSegment]] = []
    for left in range(0, length, BLOCK_MS):
        right = min(length, left + BLOCK_MS)
        block = AudioSegment.silent(duration=right - left, frame_rate=VOICE_RATE)
        while index < len(items) and _start_ms(items[index]) < right:
            item = items[index]
            if not item.tts_file:
                raise ValueError(f"Wygeneruj brakujący głos w segmencie {item.id}.")
            path = root / item.tts_file
            # A single-line regeneration may reuse untouched MP3s from an older version.
            pcm = path.with_suffix(".wav")
            voice = decode(pcm if pcm.exists() else path)
            voice = voice.set_channels(1).set_sample_width(2).set_frame_rate(VOICE_RATE)
            active.append((_start_ms(item), voice))
            index += 1
        for start, voice in active:
            offset = max(0, left - start) * VOICE_RATE // 1000
            block = block.overlay(voice.get_sample_slice(offset), position=max(0, start - left))
        active = [
            (start, voice)
            for start, voice in active
            if start + voice.duration_seconds * 1000 > right
        ]
        yield block


def mix(
    items: list[Segment],
    root: Path,
    duration: float,
    destination: Path,
    *,
    normalized: Path | None = None,
) -> None:
    length = math.ceil(duration * 1000)
    for item in items:
        end = _start_ms(item) + math.ceil(item.tts_duration * 1000)
        length = max(length, end)

    with TemporaryDirectory(dir=destination.parent) as temp:
        pcm = Path(temp) / "track.wav"
        with wave.open(str(pcm), "wb") as track:
            track.setparams((1, 2, VOICE_RATE, 0, "NONE", "not compressed"))
            for block in _blocks(items, root, length):
                track.writeframesraw(block.raw_data)
        # Both exports use the same normalized PCM, with a single lossy encode each.
        encode_voice(pcm, destination, filters="loudnorm=I=-16:LRA=11:TP=-1.5", pcm=normalized)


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
        "[0:a:0]aresample=44100,volume=0.25[bed];[1:a:0]aresample=44100[voice];"
        "[bed][voice]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.96:latency=1[mix]",
        "-map",
        "[mix]",
        "-ar",
        "44100",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "192k",
        output,
    )
