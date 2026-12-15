import time
import wave
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import history, main, storage
from app.audio.ffmpeg_utils import ffmpeg
from app.config import settings
from app.models import BUSY, Job, Segment

GOSIA = "pl_PL-gosia-medium"
DARKMAN = "pl_PL-darkman-medium"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    forbidden = Mock(side_effect=AssertionError("Regeneration uses only the saved translations"))
    monkeypatch.setattr("app.youtube.fetch_captions", forbidden)
    monkeypatch.setattr("app.jobs.transcribe", forbidden)
    monkeypatch.setattr("app.translation.get_translator", forbidden)
    with TestClient(main.app) as client:
        yield client
    forbidden.assert_not_called()


@pytest.fixture
def speech(monkeypatch):
    calls = []

    class Engine:
        def synthesize(self, text, voice, output):
            calls.append((text, voice))
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=0.5", output)

    monkeypatch.setattr("app.synthesis.get_engine", lambda _: Engine())
    return calls


def seed(*, video: bool = False, stage: str = "done") -> Job:
    job = Job(
        job_id=uuid4().hex,
        filename="YouTube · test-video1" if video else "Lecture.WAV",
        video_id="test-video1" if video else None,
        source_lang="en",
        target_lang="pl",
        provider="nllb",
        whisper_model="small",
        duration=4,
        stage=stage,
        progress=100,
        engine="piper",
        voice=GOSIA,
        speaker_voices={2: DARKMAN},
        max_tempo=1.2,
    )
    root = storage.directory(job.job_id)
    root.mkdir(parents=True)
    if not video:
        for name in ("original.wav", "normalized.wav"):
            with wave.open(str(root / name), "wb") as stream:
                stream.setparams((1, 2, 16000, 0, "NONE", ""))
                stream.writeframes(bytes(4 * 16000 * 2))
    items = [
        Segment(
            id=1, start=0.25, end=1.5, text="Hi.", translated_text="Hej!", speaker=1, edited=True
        ),
        Segment(id=2, start=2, end=3.5, text="Bye.", translated_text="Cześć!", speaker=2),
    ]
    for item in items:
        item.target_lang = "pl"
    if stage == "done":
        (root / "tts").mkdir()
        for item in items:
            item.tts_file = f"tts/seg_{item.id:04d}.mp3"
            item.tts_duration = 5
            item.overflow = True
            item.tempo = 1.2
            item.playback_start = item.start + 1
            (root / item.tts_file).write_bytes(b"old audio")
        (root / "dub.mp3").write_bytes(b"old track")
        if not video:
            (root / "mix.mp3").write_bytes(b"old mix")
    storage.save(job)
    storage.write_segments(job.job_id, items)
    return job


def snapshot(job: Job) -> dict[Path, bytes]:
    root = storage.directory(job.job_id)
    return {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def regenerate(client: TestClient, parent: Job, **kwargs) -> Job:
    result = client.post(f"/api/jobs/{parent.job_id}/regenerate", **kwargs)
    assert result.status_code == 202, result.text
    child_id = result.json()["job_id"]
    assert child_id != parent.job_id
    return wait_for_job(child_id)


def wait_for_job(child_id: str) -> Job:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        child = storage.read(child_id)
        if child.stage not in BUSY:
            return child
        time.sleep(0.05)
    pytest.fail("Regeneration timed out")


def test_new_version_preserves_the_parent_and_its_settings(client, speech):
    parent = seed()
    history.rename(parent.job_id, "Wykład")
    before = snapshot(parent)
    child = regenerate(client, parent)
    assert child.stage == "done", child.error
    assert child.parent_id == child.root_id == parent.job_id and child.version == 2
    assert history.title(child.job_id) == "Wykład"
    history.rename(child.job_id, "Drugi głos")
    assert history.title(parent.job_id) == "Wykład"
    assert (child.provider, child.engine, child.voice) == ("nllb", "piper", GOSIA)
    assert child.speaker_voices == {2: DARKMAN} and child.max_tempo == 1.2
    assert speech == [("Hej!", GOSIA), ("Cześć!", DARKMAN)]
    url = f"/api/jobs/{child.job_id}"
    assert client.get(url + "/source").status_code == 200
    assert client.get(url + "/download/mix.mp3").status_code == 200
    assert client.get(url + "/download/dub.mp3").status_code == 200
    assert client.get(url + "/audio/1").content != b"old audio"
    assert [s["start"] for s in client.get(url + "/manifest").json()] == [0.25, 2]
    assert storage.segments(child.job_id)[0].edited
    assert (
        client.put(url + "/segments", json=[{"id": 1, "translated_text": "Witaj!"}]).status_code
        == 200
    )
    assert snapshot(parent) == before


def test_translated_source_copy_fallback_and_new_options(client, speech, monkeypatch):
    parent = seed(stage="translated")
    before = snapshot(parent)
    monkeypatch.setattr(Path, "hardlink_to", Mock(side_effect=OSError("unsupported")))
    child = regenerate(
        client, parent, json={"engine": "edge-tts", "voice": "pl-PL-ZofiaNeural", "max_tempo": 1.5}
    )
    assert child.stage == "done", child.error
    assert child.engine == "edge-tts" and child.max_tempo == 1.5
    assert child.speaker_voices == {}
    assert speech == [("Hej!", "pl-PL-ZofiaNeural"), ("Cześć!", "pl-PL-ZofiaNeural")]
    for name in ("original.wav", "normalized.wav"):
        copied = storage.directory(child.job_id) / name
        assert copied.read_bytes() == before[Path(name)]
        assert not copied.samefile(storage.directory(parent.job_id) / name)
    assert snapshot(parent) == before


def test_youtube_regeneration_needs_only_saved_captions_and_keeps_family(client, speech):
    parent = seed(video=True)
    before = snapshot(parent)
    child = regenerate(client, parent, json={})
    assert child.stage == "done", child.error
    assert child.video_id == parent.video_id
    assert child.version == 2
    child_before = snapshot(child)
    next_job = regenerate(client, child, json={"speaker_voices": {"1": DARKMAN}})
    assert next_job.stage == "done" and next_job.version == 3
    assert next_job.parent_id == child.job_id and next_job.root_id == parent.job_id
    assert speech[-2:] == [("Hej!", DARKMAN), ("Cześć!", GOSIA)]
    assert client.get(f"/api/jobs/{next_job.job_id}/source").status_code == 404
    assert client.get(f"/api/jobs/{next_job.job_id}/download/mix.mp3").status_code == 404
    sibling = regenerate(client, parent, json={"speaker_voices": {}})
    assert sibling.version == 4 and sibling.parent_id == parent.job_id
    assert sibling.stage == "done" and sibling.speaker_voices == {}
    assert snapshot(parent) == before and snapshot(child) == child_before


def test_unsaved_edits_are_synthesized_only_in_the_new_version(client, speech):
    parent = seed()
    before = snapshot(parent)
    edits = [
        {"id": 1, "translated_text": "  Dzień dobry!  "},
        {"id": 2, "text": "Good night!", "translated_text": "Dobranoc!", "start": 2},
    ]
    child = regenerate(client, parent, json={"edits": edits, "max_tempo": 1.4})
    assert child.stage == "done" and child.max_tempo == 1.4
    assert speech == [("Dzień dobry!", GOSIA), ("Dobranoc!", DARKMAN)]
    items = storage.segments(child.job_id)
    assert all(s.edited for s in items)
    assert items[1].text == "Good night!" and items[1].start == 2
    url = f"/api/jobs/{child.job_id}/download/"
    assert "Good night!" in client.get(url + "original.srt").content.decode()
    assert "Dobranoc!" in client.get(url + "translated.srt").content.decode()
    assert snapshot(parent) == before


def test_invalid_edits_leave_parent_and_history_intact(client, speech):
    parent = seed()
    before = snapshot(parent)
    url = f"/api/jobs/{parent.job_id}/regenerate"
    first = {"id": 1, "translated_text": "Witaj!"}
    for edits, status in [
        ([], 422),
        ([first, first], 422),
        ([first, {"id": 2, "end": 42}], 422),
        ([first, {"id": 2, "translated_text": " "}], 422),
        ([first, {"id": 3, "text": "Unknown"}], 404),
    ]:
        assert client.post(url, json={"edits": edits}).status_code == status
    assert snapshot(parent) == before
    assert history.next_version(parent.job_id) == 2
    assert not speech


def test_failed_regeneration_leaves_no_stale_audio(client, monkeypatch):
    parent = seed()
    before = snapshot(parent)
    engine = Mock()
    engine.synthesize.side_effect = ValueError("Głos niedostępny.")
    monkeypatch.setattr("app.synthesis.get_engine", lambda _: engine)
    child = regenerate(client, parent, json={"edits": [{"id": 1, "translated_text": "Witaj!"}]})
    assert child.stage == "error" and child.error == "Głos niedostępny."
    assert snapshot(parent) == before
    items = storage.segments(child.job_id)
    assert [s.translated_text for s in items] == ["Witaj!", "Cześć!"]
    assert all(not s.tts_file and not s.overflow and s.tts_duration == 0 for s in items)
    assert all(s.playback_start is None and s.tempo == 1 for s in items)
    assert client.get(f"/api/jobs/{child.job_id}/manifest").status_code == 409
    assert client.get(f"/api/jobs/{child.job_id}/download/dub.mp3").status_code == 404


def test_invalid_regeneration_never_creates_a_version(client, speech):
    parent = seed()
    url = f"/api/jobs/{parent.job_id}/regenerate"
    assert client.post(f"/api/jobs/{uuid4().hex}/regenerate").status_code == 404
    for options in ({"voice": "missing"}, {"max_tempo": 9}, {"speaker_voices": {"6": GOSIA}}):
        assert client.post(url, json=options).status_code == 422
    root = storage.directory(parent.job_id)
    parent.filename = "unsafe.srt"
    storage.save(parent)
    assert client.post(url).status_code == 409
    parent.filename = "missing.mp3"
    storage.save(parent)
    assert client.post(url).status_code == 409
    parent.filename = "Lecture.wav"
    parent.stage = "synthesizing"
    storage.save(parent)
    assert client.post(url).status_code == 409
    parent.stage = "translated"
    storage.save(parent)
    items = storage.segments(parent.job_id)
    items[0].translated_text = ""
    storage.write_segments(parent.job_id, items)
    assert client.post(url).status_code == 409
    assert list(root.parent.iterdir()) == [root]
    assert not speech


@pytest.mark.parametrize("change_translation", [True, False])
def test_draft_keeps_unchanged_audio_and_regenerates_one_segment(
    client, speech, change_translation
):
    parent = seed()
    history.rename(parent.job_id, "Spotkanie")
    root = storage.directory(parent.job_id)
    retained = root / "tts/seg_0001.mp3"
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=220:duration=0.5", retained)
    before = snapshot(parent)
    patch = {"id": 2, "text": "Good night!"}
    if change_translation:
        patch["translated_text"] = "Dobranoc!"
    response = client.post(f"/api/jobs/{parent.job_id}/draft", json=[patch])
    assert response.status_code == 200, response.text
    result = response.json()
    child, items = result["job"], result["items"]
    assert child["parent_id"] == child["root_id"] == parent.job_id
    assert child["version"] == 2 and child["title"] == "Spotkanie"
    assert child["job_id"] != parent.job_id
    url = "/api/jobs/" + child["job_id"]
    assert child == client.get(url).json()
    assert items == client.get(url + "/segments").json()
    assert items[1]["text"] == "Good night!" and items[1]["edited"]
    assert client.get(url + "/audio/1").content == retained.read_bytes()
    if change_translation:
        assert child["stage"] == "translated" and items[1]["tts_file"] is None
        assert client.get(url + "/manifest").status_code == 409
        for path in ("/audio/2", "/download/dub.mp3", "/download/mix.mp3"):
            assert client.get(url + path).status_code == 404
    else:
        assert child["stage"] == "done"
        assert client.get(url + "/audio/2").content == b"old audio"
        assert client.get(url + "/download/dub.mp3").content == b"old track"
        assert client.get(url + "/download/mix.mp3").content == b"old mix"
    assert not speech and snapshot(parent) == before
    assert client.post(url + "/segments/2/tts").status_code == 202
    completed = wait_for_job(child["job_id"])
    assert completed.stage == "done", completed.error
    assert speech == [(items[1]["translated_text"], DARKMAN)]
    assert client.get(url + "/audio/1").content == retained.read_bytes()
    assert client.get(url + "/audio/2").content != b"old audio"
    for name in ("dub.mp3", "mix.mp3"):
        track = client.get(url + "/download/" + name)
        assert track.status_code == 200 and track.content != before[Path(name)]
    assert snapshot(parent) == before


def test_draft_noop_and_invalid_changes_do_not_create_versions(client, speech):
    parent = seed(video=True)
    history.rename(parent.job_id, "Przykład")
    before = snapshot(parent)
    url = f"/api/jobs/{parent.job_id}"
    unchanged = [{"id": 1, "text": " Hi. ", "translated_text": " Hej! "}]
    response = client.post(url + "/draft", json=unchanged)
    assert response.json() == {
        "job": client.get(url).json(),
        "items": client.get(url + "/segments").json(),
    }
    assert client.post(url + "/draft", json=[{"id": 1, "start": 10}]).status_code == 422
    assert client.post(url + "/draft", json=[{"id": 3, "text": "No."}]).status_code == 404
    assert client.get("/api/history").json()["total"] == 1
    result = client.post(url + "/draft", json=[{"id": 2, "text": "Goodbye!"}]).json()
    child = "/api/jobs/" + result["job"]["job_id"]
    assert result["job"]["video_id"] == parent.video_id
    assert client.get(child + "/source").status_code == 404
    assert client.get(child + "/download/mix.mp3").status_code == 404
    assert client.get(child + "/download/dub.mp3").content == b"old track"
    assert not speech and snapshot(parent) == before


def test_draft_requires_completed_project_and_safe_audio_paths(client):
    parent = seed(stage="translated")
    patch = [{"id": 2, "text": "Updated."}]
    assert client.post(f"/api/jobs/{parent.job_id}/draft", json=patch).status_code == 409
    parent = seed()
    items = storage.segments(parent.job_id)
    items[0].tts_file = "job.json"
    storage.write_segments(parent.job_id, items)
    before = snapshot(parent)
    assert client.post(f"/api/jobs/{parent.job_id}/draft", json=patch).status_code == 409
    assert history.next_version(parent.job_id) == 2
    assert snapshot(parent) == before


def test_submission_failure_rolls_back_history(client, monkeypatch):
    parent = seed()
    before = snapshot(parent)
    monkeypatch.setattr("app.jobs.pool.submit", Mock(side_effect=RuntimeError("queue closed")))
    with pytest.raises(RuntimeError, match="queue closed"):
        client.post(f"/api/jobs/{parent.job_id}/regenerate")
    assert history.next_version(parent.job_id) == 2
    assert client.get("/api/history").json()["total"] == 1
    assert snapshot(parent) == before
