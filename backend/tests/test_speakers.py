import wave
from pathlib import Path

import numpy as np
import pytest

from app.audio.ffmpeg_utils import normalize
from app.audio.speakers import _cluster, diarize
from app.models import Segment
from app.tts.base import get_engine


def test_speakers_are_numbered_in_order_and_short_cues_inherit() -> None:
    a, b = np.eye(2)
    assert _cluster([None, a, b, None, a], [0.1, 2, 4, 0.1, 3]) == [1, 1, 2, 2, 1]
    assert _cluster([None, None], [0.2, 0.3]) == [1, 1]


def test_single_segment_needs_no_model(tmp_path: Path) -> None:
    progress = []
    segments = [Segment(id=1, start=0, end=3, text="Cześć!")]
    assert diarize(tmp_path / "unused.wav", segments, progress.append) == [1]
    assert progress == [100]


@pytest.mark.integration
def test_alternating_piper_voices(tmp_path: Path) -> None:
    engine = get_engine("piper")
    dialogue = [
        "Czy wiesz, o której odpływa następny statek?",
        "Ostatni rejs jest dzisiaj o szóstej wieczorem.",
        "W takim razie mamy jeszcze czas na krótki spacer.",
        "Możemy też napić się kawy przy latarni morskiej.",
    ]
    path = tmp_path / "dialogue.wav"
    parts = []
    with wave.open(str(path), "wb") as track:
        track.setparams((1, 2, 16000, 0, "NONE", ""))
        for i, text in enumerate(dialogue):
            voice = "pl_PL-darkman-medium" if i % 2 else "pl_PL-gosia-medium"
            mp3, wav = tmp_path / "line.mp3", tmp_path / "line.wav"
            engine.synthesize(text, voice, mp3)
            duration = normalize(mp3, wav)
            start = track.tell() / 16000
            with wave.open(str(wav), "rb") as line:
                track.writeframes(line.readframes(line.getnframes()))
            parts.append(Segment(id=i + 1, text=text, start=start, end=start + duration))

    progress = []
    assert diarize(path, parts, progress.append) == [1, 2, 1, 2]
    assert progress == sorted(progress)
    assert progress[-1] == 100
