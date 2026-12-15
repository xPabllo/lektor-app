import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import jobs, main
from app.config import ROOT, settings
from app.models import Segment


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    with TestClient(main.app) as client:
        yield client


def wait(client: TestClient, url: str, timeout: float = 10) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = client.get(url).json()
        if state["stage"] not in ("uploaded", "transcribing", "translating", "synthesizing"):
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
