import logging
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings

logger = logging.getLogger("uvicorn.error")
FFMPEG_HINT = (
    "Brak FFmpeg. W Windows uruchom winget install Gyan.FFmpeg i otwórz terminal ponownie."
)


@lru_cache(maxsize=1)
def has_cuda() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except (ImportError, RuntimeError, OSError):
        return False


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not shutil.which("ffmpeg"):
        logger.warning(FFMPEG_HINT)
    yield


app = FastAPI(title="AI Lektor", lifespan=lifespan)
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
        "whisper_model": settings.whisper_model,
        "message": None if ffmpeg else FFMPEG_HINT,
    }
