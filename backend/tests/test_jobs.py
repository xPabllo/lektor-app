import time
from pathlib import Path
from threading import Event
from unittest.mock import Mock, call

import pytest
from fastapi.testclient import TestClient

from app import jobs, main
from app.config import ROOT, settings
from app.models import BUSY, Segment


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    with TestClient(main.app) as client:
        yield client


def wait(client: TestClient, url: str, timeout: float = 10) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = client.get(url).json()
        if state["stage"] not in BUSY:
            return state
        time.sleep(0.05)
    pytest.fail("Job timed out")


def upload_demo(client: TestClient, model: str = "small") -> str:
    response = client.post(
        "/api/jobs",
        files={"file": ("../../demo.mp3", (ROOT / "samples/demo.mp3").read_bytes(), "audio/mpeg")},
        data={"whisper_model": model},
    )
    assert response.status_code == 202, response.text
    return "/api/jobs/" + response.json()["job_id"]


@pytest.fixture
def project(client, monkeypatch):
    def fake_transcribe(path: Path, model, language, progress):
        assert path.name == "normalized.wav"
        progress(50)
        return [
            Segment(id=1, start=0.25, end=1.6, text="Hello!"),
            Segment(id=2, start=2, end=4, text="Bye."),
        ], "en"

    monkeypatch.setattr(jobs, "transcribe", fake_transcribe)
    url = upload_demo(client)
    state = wait(client, url)
    assert state["stage"] == "transcribed", state
    return url


def test_transcript(client, project):
    state = client.get(project).json()
    assert state["filename"] == "demo.mp3"
    assert 20 < state["duration"] < 21
    assert state["progress"] == 100
    assert client.get(project + "/segments").json()[0]["text"] == "Hello!"
    assert "00:00:00,250" in client.get(project + "/download/original.srt").text
    assert "Bye." in client.get(project + "/download/transcript.txt").text
    assert client.get(project + "/download/job.json").status_code == 404
    assert client.get(project + "/source", headers={"Range": "bytes=0-9"}).status_code == 206


def test_validation(client, monkeypatch):
    for name, mime in [("a.exe", "audio/mpeg"), ("a.mp3", "text/plain")]:
        result = client.post("/api/jobs", files={"file": (name, b"oops", mime)})
        assert result.status_code == 415
        assert "MP3" in result.json()["detail"]
    monkeypatch.setattr(main, "MAX_BYTES", 3)
    assert (
        client.post("/api/jobs", files={"file": ("a.mp3", b"1234", "audio/mpeg")}).status_code
        == 413
    )
    assert client.get("/api/jobs/bad_id").status_code == 404


def test_invalid_audio(client):
    response = client.post("/api/jobs", files={"file": ("a.mp3", b"oops", "audio/mpeg")})
    state = wait(client, "/api/jobs/" + response.json()["job_id"])
    assert state["stage"] == "error"
    assert "nagranie" in state["error"] or "nagran" in state["error"]


def test_edits_and_translation(client, project, monkeypatch):
    assert client.get("/api/languages").json()[0] == {"code": "pl", "name": "Polski"}
    url = project + "/segments"
    assert client.put(url, json=[{"id": 1, "start": 99}]).status_code == 422
    assert client.put(url, json=[{"id": 1, "text": "Hello there!"}]).status_code == 200
    assert client.get(url).json()[0]["edited"]
    assert "Hello there!" in client.get(project + "/download/transcript.txt").text
    assert client.post(project + "/translate", json={"provider": "invalid"}).status_code == 422

    class Translator:
        def translate(self, text, source, target, previous, following):
            assert source == "en" and target == "pl"
            assert previous == "Hello there!" or following == "Bye."
            return {"Hello there!": "Cześć!", "Bye.": "Do widzenia."}[text]

    monkeypatch.setattr("app.translation.get_translator", lambda _: Translator())
    assert client.post(project + "/translate", json={}).status_code == 202
    assert wait(client, project)["stage"] == "translated"
    assert "Cześć!" in client.get(project + "/download/translated.srt").content.decode()
    assert client.put(url, json=[{"id": 1, "translated_text": "Hej!"}]).status_code == 200
    assert client.get(url).json()[0]["translated_text"] == "Hej!"
    assert "Hej!" in client.get(project + "/download/translated.srt").text


def test_generate_and_regenerate(client, project, monkeypatch):
    from app.audio.ffmpeg_utils import ffmpeg
    from app.audio.timing import decode

    calls = []

    class Engine:
        def synthesize(self, text, voice, output):
            calls.append(text)
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=1", output)

    monkeypatch.setattr("app.synthesis.get_engine", lambda _: Engine())
    assert client.get(project + "/manifest").status_code == 409
    assert client.post(project + "/tts", json={}).status_code == 409
    assert (
        client.put(
            project + "/segments",
            json=[{"id": 1, "translated_text": "Hej!"}, {"id": 2, "translated_text": "Pa!"}],
        ).status_code
        == 200
    )
    assert client.post(project + "/tts", json={"voice": "../test"}).status_code == 422
    assert client.post(project + "/tts", json={}).status_code == 202
    state = wait(client, project)
    assert state["stage"] == "done", state
    original = client.get(project + "/download/dub.mp3")
    assert original.status_code == 200
    assert client.get(project + "/download/mix.mp3").status_code == 200
    file = settings.data_dir / "jobs" / state["job_id"] / "dub.mp3"
    assert abs(decode(file).duration_seconds - state["duration"]) <= 1
    manifest = client.get(project + "/manifest").json()
    assert [s["start"] for s in manifest] == [0.25, 2]
    assert client.get(manifest[1]["url"]).headers["content-type"] == "audio/mpeg"
    assert (
        client.put(
            project + "/segments", json=[{"id": 2, "translated_text": "Do jutra."}]
        ).status_code
        == 200
    )
    assert client.get(project + "/audio/2").status_code == 404
    assert client.get(project + "/download/dub.mp3").status_code == 404
    assert client.get(project + "/download/mix.mp3").status_code == 404
    assert client.post(project + "/segments/2/tts").status_code == 202
    assert wait(client, project)["stage"] == "done"
    assert client.get(project + "/download/dub.mp3").status_code == 200
    assert calls == ["Hej!", "Pa!", "Do jutra."]


def test_speakers_and_voices(client, project, monkeypatch):
    from app.audio.ffmpeg_utils import ffmpeg

    client.put(
        project + "/segments",
        json=[
            {"id": 1, "translated_text": "Witaj, świecie."},
            {"id": 2, "translated_text": "Dobranoc!"},
        ],
    )
    monkeypatch.setattr("app.audio.speakers.diarize", lambda *args: [1, 2])
    assert client.post(project + "/diarize").status_code == 202
    assert wait(client, project)["stage"] == "translated"
    assert [s["speaker"] for s in client.get(project + "/segments").json()] == [1, 2]
    assert client.post(project + "/segments/1/shorten").status_code == 404
    used = []

    class Engine:
        def synthesize(self, text, voice, output):
            used.append(voice)
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=1", output)

    monkeypatch.setattr("app.synthesis.get_engine", lambda _: Engine())
    assert (
        client.post(project + "/tts", json={"speaker_voices": {"1": "unknown"}}).status_code == 422
    )
    mapping = {"1": "pl_PL-gosia-medium", "2": "pl_PL-darkman-medium"}
    assert (
        client.post(
            project + "/tts", json={"engine": "piper", "speaker_voices": mapping}
        ).status_code
        == 202
    )
    assert wait(client, project)["stage"] == "done"
    assert used == list(mapping.values())


VIDEO_ID = "test-video1"


def start_youtube(client: TestClient) -> str:
    response = client.post("/api/jobs/youtube", json={"video_id": VIDEO_ID})
    assert response.status_code == 202, response.text
    return "/api/jobs/" + response.json()["job_id"]


@pytest.mark.parametrize("language", ["en", "pl"])
def test_youtube_auto_dub(client, monkeypatch, language):
    from app.audio.ffmpeg_utils import ffmpeg

    polish = ["Dzień dobry!", "Do jutra."]
    original = ["Good morning!", "See you tomorrow."] if language == "en" else polish
    captions = Mock(
        return_value=(
            [
                Segment(id=1, start=0.25, end=1.5, text=original[0]),
                Segment(id=2, start=2, end=4, text=original[1]),
            ],
            language,
        )
    )
    monkeypatch.setattr("app.youtube.fetch_captions", captions)
    transcribe = Mock(side_effect=AssertionError("YouTube jobs must not use Whisper"))
    monkeypatch.setattr(jobs, "transcribe", transcribe)
    translator = Mock()
    translator.translate.side_effect = polish
    monkeypatch.setattr("app.translation.get_translator", lambda _: translator)
    speech = []

    class Engine:
        def synthesize(self, text, voice, output):
            speech.append((text, voice))
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=1", output)

    monkeypatch.setattr("app.synthesis.get_engine", lambda _: Engine())
    url = start_youtube(client)
    state = wait(client, url)
    assert state["stage"] == "done", state
    assert state["progress"] == 100 and not state["automatic"]
    assert state["video_id"] == VIDEO_ID and state["duration"] == 4
    assert state["source_lang"] == language and state["target_lang"] == "pl"
    assert state["engine"] == "matcha"
    captions.assert_called_once_with(VIDEO_ID, None)
    transcribe.assert_not_called()
    if language == "en":
        assert state["provider"] == "nllb"
        assert translator.translate.call_args_list == [
            call(original[0], "en", "pl", "", original[1]),
            call(original[1], "en", "pl", original[0], ""),
        ]
    else:
        translator.translate.assert_not_called()
    assert speech == [(text, "male_voxcpm_2") for text in polish]
    manifest = client.get(url + "/manifest").json()
    assert [s["text"] for s in manifest] == original
    assert [s["translated_text"] for s in manifest] == polish
    assert [s["start"] for s in manifest] == [0.25, 2]
    assert client.get(manifest[0]["url"]).status_code == 200
    assert client.get(url + "/download/dub.mp3").status_code == 200
    assert polish[0] in client.get(url + "/download/translated.srt").content.decode()
    assert client.get(url + "/source").status_code == 404
    assert client.get(url + "/download/mix.mp3").status_code == 404
    assert client.post(url + "/diarize").status_code == 422
    assert client.post(url + "/tts", json={"engine": "xtts"}).status_code == 422
    assert client.post(url + "/cancel").status_code == 409


def test_youtube_validation_before_network(client, monkeypatch):
    captions = Mock()
    monkeypatch.setattr("app.youtube.fetch_captions", captions)
    for bad in ["", "too-short", "https://youtu.be/test-video1", "../filename"]:
        response = client.post("/api/jobs/youtube", json={"video_id": bad})
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], str)
    monkeypatch.setattr("app.youtube.shutil.which", lambda _: None)
    missing = client.post("/api/jobs/youtube", json={"video_id": VIDEO_ID})
    assert missing.status_code == 503
    assert "winget install Gyan.FFmpeg" in missing.json()["detail"]
    captions.assert_not_called()


def test_youtube_unavailable_captions(client, monkeypatch):
    message = "Brak publicznych napisów."
    monkeypatch.setattr("app.youtube.fetch_captions", Mock(side_effect=ValueError(message)))
    url = start_youtube(client)
    state = wait(client, url)
    assert state["stage"] == "error" and not state["automatic"]
    assert state["error"] == message
    assert client.get(url + "/segments").json() == []
    assert client.get(url + "/download/dub.mp3").status_code == 404


def test_youtube_cancellation_during_caption_fetch(client, monkeypatch):
    started, release = Event(), Event()

    def fetch(video_id, source_lang):
        started.set()
        assert release.wait(timeout=5)
        return [Segment(id=1, start=1, end=2, text="Hello!")], "en"

    translator = Mock(side_effect=AssertionError("Cancelled jobs must not start translation"))
    monkeypatch.setattr("app.youtube.fetch_captions", fetch)
    monkeypatch.setattr("app.translation.get_translator", translator)
    url = start_youtube(client)
    try:
        assert started.wait(timeout=5)
        assert client.get(url).json()["stage"] == "captions"
        assert client.post(url + "/translate", json={}).status_code == 409
        assert client.post(url + "/cancel").status_code == 202
    finally:
        release.set()
    state = wait(client, url)
    assert state["stage"] == "error" and not state["automatic"]
    assert "Anulowano" in state["error"]
    assert client.get(url + "/segments").json() == []
    assert client.post(url + "/cancel").status_code == 409
    translator.assert_not_called()


def test_youtube_reimport_is_versioned_and_uses_selected_language_and_voice(client, monkeypatch):
    from app.audio.ffmpeg_utils import ffmpeg

    def captions(video_id, language):
        source = language or "en"
        return [
            Segment(id=1, start=0.1, end=2, text="Witaj!" if source == "pl" else "Hello!")
        ], source

    class Engine:
        def synthesize(self, text, voice, output):
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=300:duration=1", output)

    monkeypatch.setattr("app.youtube.fetch_captions", captions)
    monkeypatch.setattr("app.synthesis.get_engine", lambda _: Engine())
    translator = Mock()
    translator.translate.return_value = "Cześć!"
    monkeypatch.setattr("app.translation.get_translator", lambda _: translator)
    url = start_youtube(client)
    parent = wait(client, url)
    assert parent["stage"] == "done"
    before = client.get(url + "/segments").json()
    response = client.post(
        "/api/jobs/youtube",
        json={
            "video_id": VIDEO_ID,
            "source_lang": "pl",
            "voice": "pl_PL-gosia-medium",
            "parent_id": parent["job_id"],
        },
    )
    assert response.status_code == 202
    child = wait(client, "/api/jobs/" + response.json()["job_id"])
    assert (
        child["stage"] == "done"
        and child["engine"] == "piper"
        and child["voice"] == "pl_PL-gosia-medium"
    )
    assert child["parent_id"] == parent["job_id"] and child["version"] == 2
    assert child["source_lang"] == "pl" and parent["source_lang"] == "en"
    assert translator.translate.call_count == 1
    assert client.get(url + "/segments").json() == before
    assert (
        client.post(
            "/api/jobs/youtube", json={"video_id": "test-video2", "parent_id": parent["job_id"]}
        ).status_code
        == 409
    )
    for invalid in [
        {"source_lang": "zz"},
        {"source_lang": "https://bad"},
        {"voice": "../file"},
        {"voice": "pl-PL-MarekNeural"},
    ]:
        assert (
            client.post("/api/jobs/youtube", json={"video_id": VIDEO_ID, **invalid}).status_code
            == 422
        )
    assert client.get("/api/history").json()["total"] == 2
