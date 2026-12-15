from fastapi.testclient import TestClient

from app.main import app


def test_health(monkeypatch, tmp_path):
    monkeypatch.setattr("app.main.settings.data_dir", tmp_path)
    monkeypatch.setattr("app.main.shutil.which", lambda _: None)
    with TestClient(app) as client:
        response = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert not response.json()["ffmpeg"]
        assert "winget install Gyan.FFmpeg" in response.json()["message"]
        assert isinstance(response.json()["cuda"], bool)
