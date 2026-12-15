import shutil
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse

from . import jobs, storage
from .audio import mixer, timing
from .models import Job, Segment, SpeechRequest
from .tts.base import get_engine, voices

router = APIRouter(prefix="/api")
EXAMPLES = {
    "pl": "Oto przykładowy głos lektora. Dziś zabiorę cię w podróż na wyspę.",
    "en": "This is a voice sample. Today we are sailing to the island.",
    "de": "Heute fahren wir mit dem Boot zur Insel.",
    "fr": "Aujourd'hui, nous allons sur l'île en bateau.",
    "es": "Hoy vamos a la isla en barco.",
    "it": "Oggi andiamo in barca sull'isola.",
    "uk": "Сьогодні ми пливемо на острів.",
    "cs": "Dnes plujeme na ostrov.",
    "ru": "Сегодня мы плывём на остров.",
    "ja": "今日は船で島へ行きます。",
}


def catalog(engine: str, lang: str) -> dict[str, str]:
    if engine not in {"edge-tts", "piper"} or lang not in EXAMPLES:
        raise HTTPException(422, "Nieznany silnik lub język głosu.")
    return voices(engine, lang)


@router.get("/voices")
def list_voices(engine: str = "edge-tts", lang: str = "pl") -> list[dict[str, str]]:
    return [{"id": key, "name": label} for key, label in catalog(engine, lang).items()]


@lru_cache(maxsize=24)
def preview_bytes(engine: str, lang: str, voice: str) -> bytes:
    with TemporaryDirectory() as temp:
        path = Path(temp) / "preview.mp3"
        get_engine(engine).synthesize(EXAMPLES[lang], voice, path)
        return path.read_bytes()


@router.get("/preview")
def preview(engine: str, lang: str, voice: str) -> Response:
    if voice not in catalog(engine, lang):
        raise HTTPException(422, "Wybierz głos dostępny dla tego języka.")
    try:
        return Response(preview_bytes(engine, lang, voice), media_type="audio/mpeg")
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            502, "Próbka niedostępna. Sprawdź połączenie lub wybierz Piper."
        ) from exc


def render(job: Job, items: list[Segment], seg_id: int | None) -> None:
    root = storage.directory(job.job_id)
    engine = get_engine(job.engine or "edge-tts")
    selected = [(i, s) for i, s in enumerate(items) if seg_id in (None, s.id)]
    jobs.report(job, 1, "Generowanie głosu lektora…")
    # Keep the previous version intact until synthesis and mixing succeed.
    with TemporaryDirectory(dir=root) as temp:
        work = Path(temp)
        (work / "tts").mkdir()
        for count, (index, s) in enumerate(selected, 1):
            raw = work / "raw.mp3"
            engine.synthesize(s.translated_text, job.voice or "", raw)
            s.tts_file = f"tts/seg_{s.id:04d}.mp3"
            timing.fit(items, index, raw, work / s.tts_file, job.max_tempo)
            jobs.report(job, max(1, int(90 * count / len(selected))))
        complete = all(s.tts_file for s in items)
        if complete:
            jobs.report(job, 92, "Składanie ścieżki lektora…")
            for s in items:
                if s.tts_file and not (work / s.tts_file).exists():
                    shutil.copyfile(root / s.tts_file, work / s.tts_file)
            timing.schedule(items)
            mixer.mix(items, work, job.duration, work / "dub.mp3")
        with storage.lock:
            (root / "tts").mkdir(exist_ok=True)
            for _, s in selected:
                if s.tts_file:
                    (work / s.tts_file).replace(root / s.tts_file)
            (root / "mix.mp3").unlink(missing_ok=True)
            if complete:
                (work / "dub.mp3").replace(root / "dub.mp3")
            storage.write_segments(job.job_id, items)
            job.stage = "done" if complete else "translated"
            jobs.report(
                job, 100, "Lektor jest gotowy." if complete else "Wygeneruj pozostałe fragmenty."
            )


def start(job_id: str, options: SpeechRequest, seg_id: int | None = None) -> dict[str, str]:
    with storage.lock:
        job = jobs.available(job_id)
        items = storage.segments(job_id)
        if not job.target_lang or not items or not all(s.translated_text for s in items):
            raise HTTPException(409, "Najpierw przetłumacz wszystkie segmenty.")
        if seg_id is not None and not any(s.id == seg_id for s in items):
            raise HTTPException(404, "Nie znaleziono segmentu.")
        engine = options.engine or job.engine or "edge-tts"
        allowed = catalog(engine, job.target_lang)
        voice = options.voice or (job.voice if job.voice in allowed else next(iter(allowed), None))
        if not voice or voice not in allowed:
            raise HTTPException(
                422, "Ten głos jest niedostępny. Zmień silnik lub wybierz inny głos."
            )
        job.engine = engine
        job.voice = voice
        job.max_tempo = options.max_tempo or job.max_tempo
        jobs.submit(job, "synthesizing", lambda j: render(j, items, seg_id))
        return {"job_id": job_id}


@router.post("/jobs/{job_id}/tts", status_code=202)
def synthesize(job_id: str, options: SpeechRequest) -> dict[str, str]:
    return start(job_id, options)


@router.post("/jobs/{job_id}/segments/{seg_id}/tts", status_code=202)
def regenerate(job_id: str, seg_id: int, options: SpeechRequest | None = None) -> dict[str, str]:
    return start(job_id, options or SpeechRequest(), seg_id)


@router.get("/jobs/{job_id}/manifest")
def manifest(job_id: str) -> list[dict]:
    items = storage.segments(job_id)
    if not items or not all(s.tts_file for s in items):
        raise HTTPException(409, "Najpierw wygeneruj całą ścieżkę lektora.")
    result = []
    for s in items:
        start = s.playback_start if s.playback_start is not None else s.start
        result.append(
            {
                "id": s.id,
                "start": start,
                "end": start + s.tts_duration,
                "text": s.text,
                "translated_text": s.translated_text,
                "url": f"/api/jobs/{job_id}/audio/{s.id}",
                "duration": s.tts_duration,
            }
        )
    return result


@router.get("/jobs/{job_id}/audio/{seg_id}")
def audio(job_id: str, seg_id: int) -> FileResponse:
    entry = next((s for s in storage.segments(job_id) if s.id == seg_id), None)
    path = storage.directory(job_id) / "tts" / f"seg_{seg_id:04d}.mp3"
    if not entry or not entry.tts_file or not path.is_file():
        raise HTTPException(404, "Brak nagrania tego segmentu.")
    return FileResponse(path, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
