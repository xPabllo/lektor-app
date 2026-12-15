from datetime import datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import history, jobs, storage
from app.config import settings
from app.main import app
from app.models import Job


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)


def project(**kwargs):
    job = Job(job_id=uuid4().hex, whisper_model="base", **kwargs)
    storage.directory(job.job_id).mkdir(parents=True)
    return job


def test_import_and_restart_preserve_legacy_recording_and_name(tmp_path):
    job = project(filename="Próba 01.mp3", stage="done")
    root = storage.directory(job.job_id)
    legacy = job.model_dump_json(exclude={"version", "parent_id", "root_id"}).encode()
    (root / "job.json").write_bytes(legacy)
    (root / "dub.mp3").write_bytes(b"old recording")
    with TestClient(app) as client:
        assert (tmp_path / "history.sqlite3").read_bytes().startswith(b"SQLite format 3")
        response = client.get("/api/history").json()
        assert response["total"] == 1
        item = response["items"][0]
        assert item["has_audio"] and item["version"] == 1 and item["title"] is None
        assert datetime.fromisoformat(item["created_at"]).tzinfo
        assert (
            client.put("/api/history/" + job.job_id, json={"title": "  Zażółć Gęślą  "}).status_code
            == 200
        )
    with TestClient(app) as client:
        assert client.get("/api/jobs/" + job.job_id).json()["title"] == "Zażółć Gęślą"
        renamed = client.get("/api/history", params={"q": "ZAŻÓŁĆ"}).json()["items"][0]
        assert renamed["created_at"] == item["created_at"]
        assert renamed["updated_at"] >= item["updated_at"]
        assert client.get("/api/history", params={"q": "prÓba"}).json()["total"] == 1
        assert (
            client.get("/api/jobs/" + job.job_id + "/download/dub.mp3").content == b"old recording"
        )
        assert client.put("/api/history/" + job.job_id, json={"title": None}).status_code == 200
        assert client.get("/api/jobs/" + job.job_id).json()["title"] is None
        assert (root / "job.json").read_bytes() == legacy


def test_updates_search_and_paging():
    with TestClient(app) as client:
        assert client.get("/api/history").json() == {"items": [], "total": 0}
        audio = project(filename="A_100%.ogg", stage="transcribed")
        storage.save(audio)
        clip = project(filename="Film", video_id="aBcd0123xyz", stage="captions")
        storage.save(clip)
        jobs.report(clip, 25)
        assert client.get("/api/history?source=youtube&q=ABCD").json()["items"][0]["progress"] == 25
        clip.stage = "error"
        jobs.report(clip, 25, "Przerwano")
        child = project(
            filename="Film",
            video_id=clip.video_id,
            root_id=clip.job_id,
            parent_id=clip.job_id,
            version=2,
            stage="done",
        )
        storage.save(child)
        assert history.next_version(clip.job_id) == 3
        assert client.get("/api/history?source=audio").json()["total"] == 1
        assert client.get("/api/history?q=" + clip.job_id).json()["total"] == 2
        for query in ("%", "a_"):
            assert client.get("/api/history", params={"q": query}).json()["total"] == 1
        assert client.get("/api/history", params={"q": "' OR 1=1 --"}).json()["total"] == 0
        pages = [
            client.get("/api/history", params={"limit": 1, "offset": n}).json() for n in range(4)
        ]
        assert all(page["total"] == 3 for page in pages)
        assert not pages[-1]["items"]
        rows = [page["items"][0] for page in pages[:-1]]
        assert len({row["job_id"] for row in rows}) == 3
        assert [row["created_at"] for row in rows] == sorted(
            (row["created_at"] for row in rows), reverse=True
        )
        assert not any(row["has_audio"] for row in rows)
        assert next(row for row in rows if row["job_id"] == clip.job_id)["stage"] == "error"


def test_recovery_ignores_damaged_and_missing_projects():
    job = project(filename="Speech.wav", stage="synthesizing")
    storage.save(job)
    missing = project(filename="Deleted.wav", stage="done")
    storage.save(missing)
    (storage.directory(missing.job_id) / "job.json").unlink()
    bad = project(filename="Broken.wav")
    (storage.directory(bad.job_id) / "job.json").write_bytes(b"not-json")
    mismatch = project(filename="Wrong.wav")
    (storage.directory(mismatch.job_id) / "job.json").write_text(
        job.model_dump_json(), encoding="utf-8"
    )
    with TestClient(app) as client:
        result = client.get("/api/history").json()
        assert result["total"] == 1
        assert result["items"][0]["job_id"] == job.job_id
        assert result["items"][0]["stage"] == "error"


def test_history_validation():
    with TestClient(app) as client:
        for query in ("limit=0", "limit=101", "offset=-1", "source=alll", "q=" + "a" * 256):
            assert client.get("/api/history?" + query).status_code == 422
        for job_id in ("bad-id", uuid4().hex):
            assert client.put("/api/history/" + job_id, json={"title": "demo"}).status_code == 404
        job = project(filename="Audio.mp3", stage="done")
        storage.save(job)
        for data in ({}, {"title": ""}, {"title": "   "}, {"title": "a" * 101}, {"title": "a\nb"}):
            assert client.put("/api/history/" + job.job_id, json=data).status_code == 422
        assert history.title(job.job_id) is None
