"""Build a Polish voice track from public captions without requesting media streams."""

import shutil
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from . import jobs, storage, synthesis, translation
from .audio.ffmpeg_utils import FFMPEG_HINT
from .config import settings
from .models import Job, YouTubeRequest
from .youtube_captions import fetch_captions

router = APIRouter(prefix="/api/jobs")


def prepare(job: Job) -> None:
    if not job.video_id:
        raise ValueError("Brak identyfikatora filmu.")
    jobs.report(job, 3, "Odczytywanie napisów YouTube…")
    items, source = fetch_captions(job.video_id)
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
    job.engine = "piper"
    job.voice = "pl_PL-darkman-medium"
    jobs.report(job, 0, "Przygotowywanie polskiego głosu…")
    synthesis.render(job, storage.segments(job.job_id), None)


@router.post("/youtube", status_code=202)
def from_youtube(options: YouTubeRequest) -> dict[str, str]:
    if not shutil.which("ffmpeg"):
        raise HTTPException(503, FFMPEG_HINT)
    job = Job(
        job_id=uuid4().hex,
        filename=f"YouTube · {options.video_id}",
        whisper_model=settings.whisper_model,
        video_id=options.video_id,
        automatic=True,
    )
    storage.directory(job.job_id).mkdir(parents=True)
    jobs.submit(job, "captions", prepare)
    return {"job_id": job.job_id}


@router.post("/{job_id}/cancel", status_code=202)
def cancel(job_id: str) -> dict[str, str]:
    jobs.cancel(job_id)
    return {"job_id": job_id}
