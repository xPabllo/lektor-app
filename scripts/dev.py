"""Shared dependency setup and local development server supervision."""

import argparse
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
WINDOWS = os.name == "nt"


def install(npm: str) -> None:
    requirements = BACKEND / "requirements.txt"
    marker = ROOT / ".venv" / ".requirements.sha256"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if not marker.exists() or marker.read_text() != digest:
        installer = (
            ["uv", "pip", "install", "--python", sys.executable]
            if shutil.which("uv")
            else [sys.executable, "-m", "pip", "install"]
        )
        subprocess.run([*installer, "-r", requirements], cwd=BACKEND, check=True)
        marker.write_text(digest)

    marker = FRONTEND / "node_modules" / ".package.sha256"
    digest = hashlib.sha256(
        (FRONTEND / "package.json").read_bytes()
        + (FRONTEND / "package-lock.json").read_bytes()
    ).hexdigest()
    if not marker.exists() or marker.read_text() != digest:
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=FRONTEND, check=True)
        marker.write_text(digest)


def stop(server: subprocess.Popen) -> None:
    if server.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(
            ["taskkill", "/PID", str(server.pid), "/T", "/F"],
            check=False,
            stdout=subprocess.DEVNULL,
        )
    else:
        os.killpg(server.pid, signal.SIGTERM)
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(server.pid, signal.SIGKILL)


def serve(npm: str) -> None:
    api = [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
    ]
    ui = [
        npm,
        "run",
        "dev",
        "--",
        "--host",
        "localhost",
        "--port",
        "5173",
        "--strictPort",
    ]
    servers: list[subprocess.Popen] = []
    try:
        for command, path in [(api, BACKEND), (ui, FRONTEND)]:
            servers.append(
                subprocess.Popen(
                    command,
                    cwd=path,
                    start_new_session=not WINDOWS,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0,
                )
            )
        print(
            "AI Lektor · http://localhost:5173 · Ctrl+C kończy pracę obu serwerów.",
            flush=True,
        )
        while all(server.poll() is None for server in servers):
            time.sleep(0.25)
        raise SystemExit("Serwer zakończył pracę. Sprawdź logi oraz porty 8000 i 5173.")
    finally:
        for server in reversed(servers):
            stop(server)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-install", action="store_true", help="Pomiń instalację zależności"
    )
    args = parser.parse_args()
    if sys.version_info[:2] < (3, 11):  # noqa: UP036 - bootstrap may run under an older interpreter
        raise SystemExit(
            "Utwórz środowisko .venv z Pythonem 3.11 lub nowszym. Zalecana wersja to 3.12."
        )
    npm = shutil.which("npm.cmd" if WINDOWS else "npm")
    if not npm or not shutil.which("node"):
        raise SystemExit("Zainstaluj Node.js 20+ z npm.")
    if not args.skip_install:
        install(npm)
    serve(npm)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError:
        raise SystemExit(
            "Nie udało się zainstalować zależności. Sprawdź log i dostęp do sieci."
        ) from None
