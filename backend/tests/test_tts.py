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
    assert set(voices("matcha", "pl")) == {"male_voxcpm_2", "female_voxcpm_2"}
    assert voices("matcha", "en") == {}
    with pytest.raises(ValueError, match="silnik"):
        get_engine("unknown")


@pytest.mark.parametrize("engine", ["edge-tts", "piper", "matcha"])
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


def test_matcha_reads_every_part_of_long_input(monkeypatch, tmp_path):
    import wave

    from app.tts import matcha_engine as m

    voice = "female_voxcpm_2"
    assert m._spoken_form("AI 2.5 i 3,14") == "ej aj 2 kropka 5 i 3,14"
    assert m._spoken_form("GPT-6.3") == "GPT 6 kropka 3"
    full = ("Każde zdanie jest ważne. " * 25) + "Koniec."
    mock = Mock()
    mock.phonemize.return_value = [["a", "b", "a"]]
    monkeypatch.setattr(m, "_phonemizer", lambda: mock)
    monkeypatch.setattr(m, "_load", lambda v: None)
    samples = Mock(return_value=bytes(2400))
    monkeypatch.setattr(m, "_samples", samples)
    path = tmp_path / "speech.wav"
    m.MatchaEngine().synthesize_wav(full, voice, path)
    assert samples.call_count >= 3
    assert " ".join(call.args[1] for call in mock.phonemize.call_args_list) == full
    with wave.open(str(path)) as f:
        assert f.getframerate() == 22050 and f.getnframes() >= samples.call_count * 1200


@pytest.mark.integration
@pytest.mark.parametrize("voice", ["male_voxcpm_2", "female_voxcpm_2"])
def test_matcha_polish_voices(voice, tmp_path):
    from app.audio.ffmpeg_utils import normalize

    path = tmp_path / "voice.mp3"
    get_engine("matcha").synthesize(
        "Dzień dobry. To jest próba polskiego lektora, aż do ostatniego słowa.", voice, path
    )
    assert normalize(path, tmp_path / "preview.wav") > 2
