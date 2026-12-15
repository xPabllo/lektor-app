import shutil
import wave
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from app.audio.ffmpeg_utils import ffmpeg, normalize
from app.audio.timing import decode
from app.config import ROOT, settings
from app.tts import xtts_engine as xtts


def test_local_files_and_dependencies_required(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "xtts_model_dir", None)
    assert not xtts.available()
    monkeypatch.setattr(settings, "xtts_model_dir", tmp_path)
    monkeypatch.setattr(xtts, "find_spec", lambda name: object())
    assert not xtts.available()
    for name in ("config.json", "model.pth", "vocab.json"):
        (tmp_path / name).touch()
    assert xtts.available()
    monkeypatch.setattr(xtts, "find_spec", lambda name: None)
    assert not xtts.available()


def test_rejects_bad_options_before_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "xtts_model_dir", None)
    engine = xtts.XttsEngine(tmp_path / "source.wav", "pl")
    output = tmp_path / "voice.mp3"
    with pytest.raises(ValueError, match="głos z nagrania"):
        engine.synthesize("Cześć", "../other.wav", output)
    with pytest.raises(ValueError, match="tekstu|tekst"):
        engine.synthesize(" ", "original", output)
    with pytest.raises(ValueError, match="docs/XTTS.md"):
        engine.synthesize("Cześć", "original", output)
    assert not output.exists()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg unavailable")
def test_speaker_features_are_scoped_to_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "xtts_model_dir", tmp_path)
    monkeypatch.setattr(xtts, "available", lambda: True)
    model = Mock()
    model.tokenizer.char_limits = {"pl": 224}

    def features(audio_path: str) -> tuple[str, str]:
        with wave.open(audio_path, "rb") as source:
            assert source.getframerate() == 22050
            assert source.getnchannels() == 1
            assert 9.9 <= source.getnframes() / source.getframerate() <= 10
        return "conditioning", "embedding"

    model.get_conditioning_latents.side_effect = features
    model.inference.return_value = {"wav": 0.3 * np.sin(np.arange(12_000) * 0.1)}
    monkeypatch.setattr(xtts, "_load", lambda path: model)
    reference = tmp_path / "normalized.wav"
    output = tmp_path / "voice.mp3"
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=350:sample_rate=16000:duration=12", reference)
    engine = xtts.XttsEngine(reference, "pl")
    engine.synthesize("Cześć.", "original", output)
    model.inference.assert_called_once_with(
        text="Cześć.", language="pl", gpt_cond_latent="conditioning", speaker_embedding="embedding"
    )
    assert decode(output).duration_seconds == pytest.approx(0.5, abs=0.01)
    engine.synthesize("Dzień dobry.", "original", output)
    model.get_conditioning_latents.assert_called_once()
    xtts.XttsEngine(reference, "pl").synthesize("Witaj.", "original", output)
    assert model.get_conditioning_latents.call_count == 2
    assert set(tmp_path.iterdir()) == {reference, output}


@pytest.mark.integration
def test_real_local_xtts(tmp_path: Path) -> None:
    if not xtts.available():
        pytest.skip("XTTS-v2 is not configured")
    reference = tmp_path / "reference.wav"
    output = tmp_path / "voice.mp3"
    normalize(ROOT / "samples" / "demo.mp3", reference)
    xtts.XttsEngine(reference, "pl").synthesize("Dziś płyniemy na wyspę.", "original", output)
    assert decode(output).rms > 0
