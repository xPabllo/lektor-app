from pathlib import Path
from unittest.mock import Mock

import pytest

from app.models import LANGUAGES
from app.tts.base import get_engine, voices


def test_voice_catalogue() -> None:
    assert all(voices("edge-tts", lang) for lang in LANGUAGES)
    assert set(voices("edge-tts", "pl")) == {"pl-PL-ZofiaNeural", "pl-PL-MarekNeural"}
    assert set(voices("piper", "pl")) == {"pl_PL-gosia-medium", "pl_PL-darkman-medium"}
    assert voices("piper", "ja") == {}
    with pytest.raises(ValueError, match="silnik"):
        get_engine("unknown")


@pytest.mark.parametrize("engine", ["edge-tts", "piper"])
def test_voice_must_be_allowlisted(engine: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="głos"):
        get_engine(engine).synthesize("Cześć.", "pl_PL-../../custom", tmp_path / "test.mp3")
    assert not list(tmp_path.iterdir())


def test_edge_offline_hint_and_atomic_output(monkeypatch, tmp_path: Path) -> None:
    path = tmp_path / "speech.mp3"
    path.write_bytes(b"old")
    monkeypatch.setattr("edge_tts.Communicate", Mock(side_effect=ConnectionError()))
    with pytest.raises(ValueError, match="Piper"):
        get_engine("edge-tts").synthesize("Dzień dobry.", "pl-PL-ZofiaNeural", path)
    assert path.read_bytes() == b"old"


@pytest.mark.integration
@pytest.mark.parametrize("voice", ["pl_PL-gosia-medium", "pl_PL-darkman-medium"])
def test_piper_polish_voice(voice: str, tmp_path: Path) -> None:
    from app.audio.ffmpeg_utils import normalize

    output = tmp_path / "speech.mp3"
    get_engine("piper").synthesize("Dzień dobry. To jest próba mikrofonu.", voice, output)
    assert normalize(output, tmp_path / "speech.wav") > 1
