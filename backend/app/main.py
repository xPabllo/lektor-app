import logging
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteError

from . import history, jobs, storage, synthesis, translation, youtube
from .audio.ffmpeg_utils import FFMPEG_HINT
from .config import ROOT, settings
from .models import (
    LANGUAGES,
    HistoryEntry,
    HistoryPage,
    Job,
    JobStatus,
    RenameRequest,
    Segment,
    WhisperModel,
)
from .stt.whisper_stt import has_cuda
from .translate.base import providers
from .translate.nllb_tr import LANGUAGES as CAPTION_LANGUAGES
from .tts.xtts_engine import available as xtts_available

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not shutil.which("ffmpeg"):
        logger.warning(FFMPEG_HINT)
    jobs.recover()
    yield


app = FastAPI(title="AI Lektor", lifespan=lifespan)
app.include_router(translation.router)
app.include_router(synthesis.router)
app.include_router(youtube.router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health() -> dict:
    ffmpeg = bool(shutil.which("ffmpeg"))
    return {
        "ffmpeg": ffmpeg,
        "cuda": has_cuda(),
        "providers": providers(),
        "caption_languages": sorted(CAPTION_LANGUAGES),
        "xtts": xtts_available(),
        "whisper_model": settings.whisper_model,
        "message": None if ffmpeg else FFMPEG_HINT,
    }


MIME = {
    ".mp3": {"audio/mpeg", "audio/mp3", "audio/x-mp3"},
    ".wav": {"audio/wav", "audio/wave", "audio/x-wav", "audio/vnd.wave"},
    ".m4a": {"audio/mp4", "audio/x-m4a", "audio/m4a", "video/mp4"},
    ".ogg": {"audio/ogg", "application/ogg", "audio/vorbis"},
}
MAX_BYTES = 200 * 1024 * 1024
DOWNLOADS = {"original.srt", "translated.srt", "dub.mp3", "mix.mp3", "transcript.txt"}


@app.exception_handler(StarletteError)
async def http_error(_: Request, exc: StarletteError) -> JSONResponse:
    labels = {
        "Method Not Allowed": "Ta metoda jest niedostępna.",
        "Not Found": "Nie znaleziono zasobu.",
    }
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={"detail": labels.get(exc.detail, exc.detail)},
    )


@app.exception_handler(Exception)
async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    logger.error("Request failed", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Nie udało się wykonać operacji. Sprawdź log aplikacji i miejsce na dysku."
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422, content={"detail": "Nieprawidłowe dane. Sprawdź plik i wybrane opcje."}
    )


@app.get("/api/sample")
def sample() -> FileResponse:
    return FileResponse(ROOT / "samples" / "demo.mp3", media_type="audio/mpeg")


@app.post("/api/jobs", status_code=202)
def upload(
    file: UploadFile,
    source_lang: Annotated[str | None, Form(pattern="^(auto|[a-z]{2,3})$")] = None,
    whisper_model: Annotated[WhisperModel | None, Form()] = None,
) -> dict[str, str]:
    if not shutil.which("ffmpeg"):
        raise HTTPException(503, FFMPEG_HINT)
    name = Path((file.filename or "").replace("\\", "/")).name
    ext = Path(name).suffix.lower()
    if ext not in MIME or (file.content_type or "").split(";")[0].lower() not in MIME[ext]:
        raise HTTPException(415, "Wybierz nagranie MP3, WAV, M4A lub OGG o zgodnym typie audio.")
    if source_lang not in (None, "auto") and source_lang not in LANGUAGES:
        raise HTTPException(
            422, "Wybierz język nagrania z listy albo użyj wykrywania automatycznego."
        )
    if file.size == 0:
        raise HTTPException(400, "Plik jest pusty. Wybierz inne nagranie.")
    if file.size and file.size > MAX_BYTES:
        raise HTTPException(413, "Plik przekracza limit 200 MB.")
    job = Job(
        job_id=uuid4().hex,
        filename=name,
        source_lang=None if source_lang == "auto" else source_lang,
        whisper_model=whisper_model or settings.whisper_model,
    )
    root = storage.directory(job.job_id)
    root.mkdir(parents=True)
    try:
        with (root / f"original{ext}").open("xb") as output:
            while chunk := file.file.read(1024 * 1024):
                if output.tell() + len(chunk) > MAX_BYTES:
                    raise HTTPException(413, "Plik przekracza limit 200 MB.")
                output.write(chunk)
        storage.save(job)
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    jobs.submit(job, "transcribing", jobs.recognize)
    return {"job_id": job.job_id}


@app.get("/api/history")
def list_projects(
    q: Annotated[str, Query(max_length=255)] = "",
    source: history.Source = "all",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
) -> HistoryPage:
    with storage.lock:
        rows, total = history.search(q, source, limit, offset)
        items = []
        for row in rows:
            job = storage.read(row["job_id"])
            items.append(
                HistoryEntry(
                    **job.model_dump(),
                    title=row["title"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    has_audio=(storage.directory(job.job_id) / "dub.mp3").is_file(),
                )
            )
        return HistoryPage(items=items, total=total)


@app.put("/api/history/{job_id}")
def rename_project(job_id: str, request: RenameRequest) -> RenameRequest:
    with storage.lock:
        storage.read(job_id)
        history.rename(job_id, request.title)
        return request


@app.get("/api/jobs/{job_id}")
def status(job_id: str) -> JobStatus:
    with storage.lock:
        return JobStatus(**storage.read(job_id).model_dump(), title=history.title(job_id))


@app.get("/api/jobs/{job_id}/segments")
def segments(job_id: str) -> list[Segment]:
    return storage.segments(job_id)


@app.get("/api/jobs/{job_id}/source")
def source(job_id: str) -> FileResponse:
    storage.read(job_id)
    path = storage.directory(job_id) / "normalized.wav"
    if not path.is_file():
        raise HTTPException(404, "Nagranie nie jest jeszcze gotowe.")
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/jobs/{job_id}/download/{name}")
def download(job_id: str, name: str) -> FileResponse:
    if name not in DOWNLOADS:
        raise HTTPException(404, "Nieznany format eksportu.")
    storage.read(job_id)
    path = storage.directory(job_id) / name
    if not path.is_file():
        raise HTTPException(404, "Ten plik nie jest jeszcze gotowy.")
    return FileResponse(path, filename=name, headers={"Cache-Control": "no-store"})
