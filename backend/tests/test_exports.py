import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.export.srt import format_srt_time, render_srt
from app.export.txt import render_txt
from app.models import Segment


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "00:00:00,000"),
        (0.0004, "00:00:00,000"),
        (0.0005, "00:00:00,001"),
        (62.345, "00:01:02,345"),
        (59.9995, "00:01:00,000"),
        (3599.9999, "01:00:00,000"),
        (90061.007, "25:01:01,007"),
    ],
)
def test_srt_time(seconds: float, expected: str) -> None:
    assert format_srt_time(seconds) == expected


@pytest.fixture
def segments() -> list[Segment]:
    return [
        Segment(id=1, start=0, end=1.5, text="Good morning!"),
        Segment(
            id=3,
            start=2.345,
            end=5.1,
            text="How are you?\r\n\r\n All good?",
            translated_text="Jak się masz?\nWszystko dobrze?",
        ),
    ]


def test_transcript_and_subtitles(segments: list[Segment]) -> None:
    assert render_txt(segments) == "Good morning!\nHow are you? All good?\n"
    assert render_srt(segments) == (
        "1\n00:00:00,000 --> 00:00:01,500\nGood morning!\n\n"
        "2\n00:00:02,345 --> 00:00:05,100\nHow are you?\nAll good?\n\n"
    )
    assert render_srt(segments, translated=True) == (
        "1\n00:00:02,345 --> 00:00:05,100\nJak się masz?\nWszystko dobrze?\n\n"
    )
    assert render_txt([]) == render_srt([]) == ""


def test_submillisecond_cue_has_positive_duration() -> None:
    cue = Segment(id=1, start=1.0001, end=1.0002, text="Hi")
    assert "00:00:01,000 --> 00:00:01,001" in render_srt([cue])


@pytest.mark.skipif(not shutil.which("ffprobe"), reason="ffprobe unavailable")
def test_ffprobe_reads_subtitles(segments: list[Segment], tmp_path: Path) -> None:
    path = tmp_path / "translated.srt"
    path.write_text(render_srt(segments, translated=True), encoding="utf-8")
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_name:packet=pts_time,duration_time",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        check=True,
    )
    data = json.loads(result.stdout)
    assert data["streams"][0]["codec_name"] == "subrip"
    assert len(data["packets"]) == 1
    assert float(data["packets"][0]["pts_time"]) == pytest.approx(2.345)
    assert float(data["packets"][0]["duration_time"]) == pytest.approx(2.755)
