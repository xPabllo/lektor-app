"""Build a Polish voice track from public captions without requesting media streams."""

import shutil
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from . import history, jobs, storage, synthesis, translation
from .audio.ffmpeg_utils import FFMPEG_HINT
from .config import settings
from .models import Job, YouTubeRequest
from .translate.nllb_tr import LANGUAGES
from .tts.base import MATCHA_VOICES, PIPER_VOICES
from .youtube_captions import fetch_captions

router = APIRouter(prefix="/api/jobs")


def prepare(job: Job) -> None:
    if not job.video_id:
        raise ValueError("Brak identyfikatora filmu.")
    jobs.report(job, 3, "Odczytywanie napisów YouTube…")
    items, source = fetch_captions(job.video_id, job.source_lang)
    jobs.check_cancelled(job)
    if not items:
        raise ValueError("Brak dostępnych wypowiedzi w napisach. Wybierz inny film lub plik audio.")
    job.source_lang = source
    job.duration = max(item.end for item in items)
    storage.write_segments(job.job_id, items)
    # Stay busy between stages so that no editor can race the automatic pipeline.
    job.stage = "translating"
    translation.translate(job, "pl", "nllb")
    job.stage = "synthesizing"
    jobs.report(job, 0, "Przygotowywanie polskiego głosu…")
    synthesis.render(job, storage.segments(job.job_id), None)


@router.post("/youtube", status_code=202)
def from_youtube(options: YouTubeRequest) -> dict[str, str]:
    if not shutil.which("ffmpeg"):
        raise HTTPException(503, FFMPEG_HINT)
    if options.source_lang is not None and options.source_lang not in LANGUAGES:
        raise HTTPException(422, "Wybierz język dostępny na liście napisów.")
    if options.voice in MATCHA_VOICES["pl"]:
        engine = "matcha"
    elif options.voice in PIPER_VOICES["pl"]:
        engine = "piper"
    else:
        raise HTTPException(422, "Wybierz dostępny polski głos lokalny.")
    job = Job(
        job_id=uuid4().hex,
        filename=f"YouTube · {options.video_id}",
        whisper_model=settings.whisper_model,
        video_id=options.video_id,
        source_lang=options.source_lang,
        engine=engine,
        voice=options.voice,
        automatic=True,
    )
    with storage.lock:
        if options.parent_id:
            parent = jobs.available(options.parent_id)
            if parent.video_id != job.video_id:
                raise HTTPException(409, "Wybierz ten sam film co w wersji źródłowej.")
            job.parent_id = parent.job_id
            job.root_id = parent.root_id or parent.job_id
            job.version = history.next_version(job.root_id)
        path = storage.directory(job.job_id)
        path.mkdir(parents=True)
        try:
            jobs.submit(job, "captions", prepare)
        except Exception:
            shutil.rmtree(path, ignore_errors=True)
            history.discard(job.job_id)
            raise
    return {"job_id": job.job_id}


@router.post("/{job_id}/cancel", status_code=202)
def cancel(job_id: str) -> dict[str, str]:
    jobs.cancel(job_id)
    return {"job_id": job_id}
