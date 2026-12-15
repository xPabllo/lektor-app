import math
import shutil
from itertools import pairwise
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.audio import mixer, timing
from app.audio.ffmpeg_utils import ffmpeg
from app.models import Segment


def segment(number: int, start: float, end: float, duration: float = 0) -> Segment:
    return Segment(id=number, start=start, end=end, text="Hi", tts_duration=duration)


@pytest.mark.parametrize(
    ("raw", "adjusted", "rate", "overflow"),
    [(1.8, 1.8, 1.0, False), (2.4, 2.0, 1.2, False), (4.05, 3.0, 1.35, True)],
)
def test_fit(
    raw: float,
    adjusted: float,
    rate: float,
    overflow: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    items = [segment(1, 1, 2), segment(2, 3, 5)]
    source, destination = tmp_path / "source.mp3", tmp_path / "adjusted.mp3"
    source.write_bytes(b"mock")
    monkeypatch.setattr(
        timing,
        "decode",
        Mock(side_effect=[Mock(duration_seconds=raw), Mock(duration_seconds=adjusted)]),
    )
    run = Mock()
    monkeypatch.setattr(timing, "ffmpeg", run)
    timing.fit(items, 0, source, destination)
    assert timing.slot(items, 0) == 2
    assert items[0].tts_duration == pytest.approx(adjusted)
    assert items[0].tempo == pytest.approx(rate)
    assert items[0].overflow is overflow
    if rate == 1:
        run.assert_not_called()
        assert destination.read_bytes() == source.read_bytes()
    else:
        assert run.call_args.args[3].startswith(f"atempo={rate}")
        assert ("atrim=" in run.call_args.args[3]) is not overflow


def test_last_slot() -> None:
    assert timing.slot([segment(1, 3.25, 4.5)], 0) == 2.25


def test_last_caption_has_no_guaranteed_trailing_silence() -> None:
    items = [segment(1, 1, 2, 1.5), segment(2, 3.25, 4.5, 1.55)]
    assert timing.slot(items, 0, last_padding=0) == 2.25
    assert timing.slot(items, 1, last_padding=0) == 1.25
    timing.schedule(items, last_padding=0)
    assert not items[0].overflow and items[1].overflow
    timing.schedule(items)
    assert not items[1].overflow


@pytest.mark.parametrize("factor", [0.2, 1.25, 2.0, 2.5, 6.0, 10.2])
def test_filter_chain(factor: float) -> None:
    rates = [float(part.removeprefix("atempo=")) for part in timing.atempo(factor).split(",")]
    assert all(0.5 <= rate <= 2.0 for rate in rates)
    assert math.prod(rates) == pytest.approx(factor)


def test_offsets_accumulate_then_expire_in_silence() -> None:
    items = [
        segment(1, 0, 1, 3.5),
        segment(2, 2, 3, 3.0),
        segment(3, 4, 5, 1.0),
        segment(4, 6, 7, 1.25),
        segment(5, 9, 10, 1.3),
        segment(6, 10, 11, 0.6),
    ]
    timing.schedule(items)
    assert [s.playback_start for s in items] == [0, 3, 5.5, 6.5, 9, 10]
    for current, following in pairwise(items):
        assert current.playback_start >= current.start
        assert current.playback_start + current.tts_duration - following.playback_start <= 0.5
    items[0].tts_duration = items[1].tts_duration = 1.0
    timing.schedule(items)
    assert [s.playback_start for s in items] == [s.start for s in items]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg unavailable")
def test_real_audio_fit_and_mix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw = tmp_path / "tone.mp3"
    output = tmp_path / "dub.mp3"
    source = "sine=frequency=440:sample_rate=24000:duration=2.4"
    ffmpeg("-f", "lavfi", "-i", source, raw)
    items = [segment(1, 0.6, 1.0), segment(2, 1.6, 2.4)]
    for index, item in enumerate(items):
        item.tts_file = f"seg_{index}.mp3"
        timing.fit(items, index, raw, tmp_path / item.tts_file, max_tempo=3.0)
    assert items[0].tempo == pytest.approx(2.4)
    assert items[0].tts_duration == pytest.approx(1.0, abs=0.04)
    assert items[1].tts_duration == pytest.approx(1.8, abs=0.04)
    timing.schedule(items)
    assert not any(item.overflow for item in items)
    monkeypatch.setattr(mixer, "BLOCK_MS", 1000)
    mixer.mix(items, tmp_path, 4, output)
    audio = timing.decode(output)
    assert audio.duration_seconds == pytest.approx(4.0, abs=0.05)
    assert audio[:550].dBFS < -70
    assert audio[640:750].dBFS > -40
    assert audio[1020:1150].dBFS > -40
    assert audio[3050:3200].dBFS > -40
    assert audio[3500:].dBFS < -70
    mixer.mix(items, tmp_path, 2.4, output)
    assert items[1].overflow
    assert 2.4 <= timing.decode(output).duration_seconds < 3.4
    timing.schedule(items)
    assert not items[1].overflow


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg unavailable")
def test_real_silence_measurement(tmp_path: Path) -> None:
    path = tmp_path / "silence.mp3"
    ffmpeg("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono:d=1.234", path)
    assert timing.decode(path).duration_seconds == pytest.approx(1.234, abs=0.001)
