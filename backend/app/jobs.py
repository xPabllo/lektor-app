import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from fastapi import HTTPException

from . import storage
from .audio.ffmpeg_utils import normalize
from .models import BUSY, Job, Stage
from .stt.whisper_stt import transcribe

logger = logging.getLogger("uvicorn.error")
pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lektor")


def report(job: Job, progress: int, message: str | None = None) -> None:
    job.progress = min(100, max(0, progress))
    if message:
        logger.info("%s %s: %s", job.job_id, job.stage, message)
        job.message = message
    storage.save(job)


def recover() -> None:
    for path in (storage.settings.data_dir / "jobs").glob("*/job.json"):
        try:
            job = storage.read(path.parent.name)
            if job.stage in BUSY:
                job.stage = "error"
                job.error = "Serwer został wyłączony podczas przetwarzania. Ponów ostatni krok."
                report(job, 0, job.error)
        except (ValueError, HTTPException, OSError):
            logger.warning("Cannot restore job %s", path.parent.name)


def available(job_id: str) -> Job:
    job = storage.read(job_id)
    if job.stage in BUSY:
        raise HTTPException(409, "Poczekaj na zakończenie trwającej operacji.")
    return job


def submit(job: Job, stage: Stage, action: Callable[[Job], None]) -> None:
    def run() -> None:
        try:
            action(job)
        except Exception as exc:
            logger.exception("Job %s failed at %s", job.job_id, stage)
            job.error = (
                str(exc)
                if isinstance(exc, ValueError)
                else {
                    "transcribing": "Nie udało się rozpoznać mowy. Sprawdź nagranie i połączenie potrzebne do pobrania modelu.",
                    "translating": "Tłumaczenie nie powiodło się. Sprawdź dostęp do modelu lub konfigurację dostawcy.",
                    "synthesizing": "Nie udało się wygenerować mowy. Sprawdź połączenie lub wybierz Piper.",
                }[stage]
            )
            job.stage = "error"
            report(job, job.progress, job.error)

    job.stage = stage
    job.error = None
    report(job, 0, "Zadanie czeka w kolejce.")
    pool.submit(run)


def recognize(job: Job) -> None:
    root = storage.directory(job.job_id)
    report(job, 1, "Przygotowywanie nagrania…")
    job.duration = normalize(next(root.glob("original.*")), root / "normalized.wav")
    report(job, 5, "Ładowanie modelu Whisper i rozpoznawanie mowy…")
    items, language = transcribe(
        root / "normalized.wav",
        job.whisper_model,
        job.source_lang,
        lambda n: report(job, 5 + int(n * 0.94)),
    )
    if not items:
        raise ValueError("Nie wykryto mowy. Wybierz nagranie z wyraźnym głosem.")
    job.source_lang = language
    storage.write_segments(job.job_id, items)
    job.stage = "transcribed"
    report(job, 100, "Transkrypcja jest gotowa.")
