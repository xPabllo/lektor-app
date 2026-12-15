import math
import shutil
from itertools import pairwise
from pathlib import Path
from unittest.mock import Mock

import pytest

from app import storage, synthesis
from app.audio import mixer, timing
from app.audio.ffmpeg_utils import ffmpeg
from app.config import settings
from app.models import Job, Segment


def segment(number: int, start: float, end: float, duration: float = 0) -> Segment:
    return Segment(id=number, start=start, end=end, text="Hi", tts_duration=duration)


@pytest.mark.parametrize(
    ("raw", "adjusted", "rate", "overflow"),
    [
        (1.8, 1.8, 1.0, False),
        (2.01, 2.01, 1.0, False),
        (2.4, 2.0, 1.2, False),
        (4.05, 3.0, 1.35, True),
    ],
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
    monkeypatch.setattr(timing, "encode_voice", run)
    timing.fit(items, 0, source, destination, max_tempo=1.35)
    assert timing.slot(items, 0) == 2
    assert items[0].tts_duration == pytest.approx(adjusted)
    assert items[0].tempo == pytest.approx(rate)
    assert items[0].overflow is overflow
    if rate == 1:
        run.assert_not_called()
        assert destination.read_bytes() == source.read_bytes()
    else:
        assert run.call_args.kwargs["filters"] == f"atempo={rate}"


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
    assert [s.playback_start for s in items] == [0, 3.5, 6.5, 7.5, 9, 10.3]
    for current, following in pairwise(items):
        assert current.playback_start >= current.start
        assert current.playback_start + current.tts_duration <= following.playback_start
    items[0].tts_duration = items[1].tts_duration = items[4].tts_duration = 1.0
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
    audio = timing.decode(output)
    assert audio.duration_seconds == pytest.approx(
        items[1].playback_start + items[1].tts_duration, abs=0.002
    )
    assert audio[-100:].dBFS > -40


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg unavailable")
def test_real_silence_measurement(tmp_path: Path) -> None:
    path = tmp_path / "silence.mp3"
    ffmpeg("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono:d=1.234", path)
    assert timing.decode(path).duration_seconds == pytest.approx(1.234, abs=0.001)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg unavailable")
@pytest.mark.parametrize("video", [False, True])
def test_full_render_includes_the_last_utterance(tmp_path, monkeypatch, video):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    job = Job(
        job_id="a" * 32,
        filename="speech.wav",
        video_id="test-video1" if video else None,
        whisper_model="small",
        duration=1.8,
        max_tempo=1.15,
    )
    root = storage.directory(job.job_id)
    root.mkdir(parents=True)
    if not video:
        ffmpeg("-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=1.8", root / "original.wav")
    items = [segment(1, 0.1, 0.5), segment(2, 0.6, 1.5)]
    items[0].translated_text = "Pierwsze zdanie."
    items[1].translated_text = "Drugie zdanie i jego ostatnie słowa."
    anchors = [(s.id, s.start, s.end) for s in items]
    spoken = []

    class Engine:
        def synthesize_wav(self, text, voice, output):
            spoken.append(text)
            duration = 1 if len(spoken) == 1 else 3.2
            ffmpeg(
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=700:sample_rate=22050:duration={duration}",
                output,
            )

        def synthesize(self, text, voice, output):
            pytest.fail("Lossless synthesis is available")

    monkeypatch.setattr(synthesis, "resolve_engine", lambda *_: Engine())
    synthesis.render(job, items, None)

    assert [(s.id, s.start, s.end) for s in items] == anchors
    assert spoken == [s.translated_text for s in items]
    assert all(s.tempo == 1.15 and s.overflow for s in items)
    manifest = synthesis.manifest(job.job_id)
    assert [s["translated_text"] for s in manifest] == spoken
    assert manifest[0]["end"] <= manifest[1]["start"]
    end = manifest[1]["end"]
    assert end == pytest.approx(0.1 + (1 + 3.2) / 1.15, abs=0.05)
    assert end > job.duration + 1
    assert not list((root / "tts").glob("*.wav"))
    for s in items:
        preview = timing.decode(root / s.tts_file)
        assert preview.duration_seconds == pytest.approx(s.tts_duration, abs=0.002)
    assert (root / "mix.mp3").exists() is not video
    for name in ["dub.mp3"] if video else ["dub.mp3", "mix.mp3"]:
        track = timing.decode(root / name)
        assert track.duration_seconds == pytest.approx(end, abs=0.01)
        assert track[-100:].dBFS > -40


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg unavailable")
@pytest.mark.parametrize(("last_word", "rate"), [(8.5, 0.9), (5.0, 1.0), (None, 1.0)])
def test_short_translation_follows_speech_not_caption_window(tmp_path, last_word, rate):
    items = [segment(1, 2.4, 10), segment(2, 10, 12)]
    items[0].last_word_start = last_word
    raw = tmp_path / "raw.wav"
    output = tmp_path / "tts.mp3"
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=300:duration=3", raw)
    timing.fit(items, 0, raw, output)
    timing.schedule(items)
    assert items[0].tempo == pytest.approx(rate)
    assert items[0].tts_duration == pytest.approx(3 / rate, abs=0.05)
    assert items[0].playback_start == 2.4 and items[1].playback_start == 10
