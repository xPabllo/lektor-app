import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi import HTTPException

from . import history, storage
from .audio.ffmpeg_utils import normalize
from .models import BUSY, Job, Stage
from .stt.whisper_stt import transcribe

logger = logging.getLogger("uvicorn.error")
pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lektor")
_cancellations: dict[str, Event] = {}


class Cancelled(Exception):
    pass


def cancel(job_id: str) -> None:
    with storage.lock:
        job = storage.read(job_id)
        if not job.automatic or job_id not in _cancellations:
            raise HTTPException(409, "Przygotowanie lektora już się zakończyło.")
        _cancellations[job_id].set()


def check_cancelled(job: Job) -> None:
    signal = _cancellations.get(job.job_id)
    if signal and signal.is_set():
        raise Cancelled


def report(job: Job, progress: int, message: str | None = None) -> None:
    if job.automatic and job.stage in BUSY:
        check_cancelled(job)
        if job.stage == "translating":
            progress = 10 + int(progress * 0.45)
        elif job.stage == "synthesizing":
            progress = 55 + int(progress * 0.44)
    job.progress = min(100, max(0, progress))
    if message:
        logger.info("%s %s: %s", job.job_id, job.stage, message)
        job.message = message
    storage.save(job, index=bool(message) or job.stage not in BUSY)


def recover() -> None:
    records = []
    for path in (storage.settings.data_dir / "jobs").glob("*/job.json"):
        try:
            job = storage.read(path.parent.name)
            if job.stage in BUSY:
                job.stage = "error"
                job.automatic = False
                job.error = "Serwer został wyłączony podczas przetwarzania. Ponów ostatni krok."
                report(job, 0, job.error)
            records.append((job, path))
        except (ValueError, HTTPException, OSError):
            logger.warning("Cannot restore job %s", path.parent.name)
    history.sync(records)


def available(job_id: str) -> Job:
    job = storage.read(job_id)
    if job.stage in BUSY:
        raise HTTPException(409, "Poczekaj na zakończenie trwającej operacji.")
    return job


def submit(job: Job, stage: Stage, action: Callable[[Job], None]) -> None:
    def run() -> None:
        try:
            check_cancelled(job)
            action(job)
        except Cancelled:
            job.stage = "error"
            job.automatic = False
            job.error = "Anulowano przygotowanie lektora."
            report(job, 0, job.error)
        except Exception as exc:
            logger.exception("Job %s failed at %s", job.job_id, job.stage)
            job.error = (
                str(exc)
                if isinstance(exc, ValueError)
                else {
                    "captions": "Nie udało się odczytać napisów z YouTube. Sprawdź link lub wybierz plik audio.",
                    "transcribing": "Nie udało się rozpoznać mowy. Sprawdź nagranie i połączenie potrzebne do pobrania modelu.",
                    "translating": "Tłumaczenie nie powiodło się. Sprawdź dostęp do modelu lub konfigurację dostawcy.",
                    "synthesizing": "Nie udało się wygenerować mowy. Sprawdź połączenie lub wybierz Piper.",
                }.get(job.stage, "Nie udało się przygotować lektora. Spróbuj ponownie.")
            )
            job.stage = "error"
            job.automatic = False
            report(job, job.progress, job.error)
        finally:
            with storage.lock:
                _cancellations.pop(job.job_id, None)

    job.stage = stage
    job.error = None
    if job.automatic:
        _cancellations[job.job_id] = Event()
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
