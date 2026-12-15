import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.audio.ffmpeg_utils import normalize
from app.stt import whisper_stt


@pytest.mark.integration
def test_real_whisper(tmp_path: Path) -> None:
    sample = Path(__file__).resolve().parents[2] / "samples" / "demo.mp3"
    wave = tmp_path / "demo.wav"
    duration = normalize(sample, wave)
    progress: list[int] = []
    parts, language = whisper_stt.transcribe(
        wave, os.environ.get("TEST_WHISPER_MODEL", "tiny"), None, progress.append
    )
    assert language == "en"
    assert len(parts) >= 2
    assert all(0 <= p.start < p.end <= duration for p in parts)
    assert [p.start for p in parts] == sorted(p.start for p in parts)
    assert "island" in " ".join(p.text for p in parts).lower()
    assert progress and progress == sorted(progress)


def test_missing_gpu_libraries(monkeypatch, tmp_path: Path) -> None:
    import wave

    path = tmp_path / "silence.wav"
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, 16000, 0, "NONE", ""))
        file.writeframes(bytes(32000))
    gpu, cpu = Mock(), Mock()
    gpu.transcribe.side_effect = RuntimeError("Library cublas64_12.dll not found")
    cpu.transcribe.return_value = ([], SimpleNamespace(language="en"))
    load = Mock(side_effect=[gpu, cpu, cpu])
    monkeypatch.setattr(whisper_stt, "has_cuda", lambda: True)
    monkeypatch.setattr(whisper_stt, "_load", load)
    monkeypatch.setattr(whisper_stt, "_cpu_only", set())
    for _ in range(2):
        assert whisper_stt.transcribe(path, "small", "en", Mock()) == ([], "en")
    assert [call.args[1] for call in load.call_args_list] == ["cuda", "cpu", "cpu"]
    assert cpu.transcribe.call_args.kwargs == {
        "language": "en",
        "word_timestamps": True,
        "vad_filter": True,
    }
