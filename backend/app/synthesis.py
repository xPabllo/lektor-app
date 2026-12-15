import shutil
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse

from . import history, jobs, storage, versions
from .audio import mixer, timing
from .models import DraftResult, Edit, Job, JobStatus, RegenerateRequest, Segment, SpeechRequest
from .translation import apply_edits, clear_audio
from .tts import xtts_engine
from .tts.base import TTSEngine, get_engine, voices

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
    if engine == "matcha" and lang == "pl":
        return voices(engine, lang)
    if engine == "xtts" and xtts_engine.available() and lang in xtts_engine.LANGUAGES:
        return {"original": "Głos z nagrania"}
    if engine not in {"edge-tts", "piper"} or lang not in EXAMPLES:
        raise HTTPException(422, "Nieznany silnik lub język głosu.")
    return voices(engine, lang)


@router.get("/voices")
def list_voices(engine: str = "edge-tts", lang: str = "pl") -> list[dict[str, str]]:
    return [{"id": key, "name": label} for key, label in catalog(engine, lang).items()]


def resolve_engine(engine: str, lang: str, job_id: str | None) -> TTSEngine:
    if engine != "xtts":
        return get_engine(engine)
    if not job_id:
        raise HTTPException(422, "Wybierz nagranie wzorcowe.")
    if storage.read(job_id).video_id:
        raise HTTPException(422, "Klonowanie głosu wymaga własnego pliku audio.")
    return xtts_engine.XttsEngine(storage.directory(job_id) / "normalized.wav", lang)


@lru_cache(maxsize=24)
def preview_bytes(engine: str, lang: str, voice: str, job_id: str | None) -> bytes:
    with TemporaryDirectory() as temp:
        path = Path(temp) / "preview.mp3"
        resolve_engine(engine, lang, job_id).synthesize(EXAMPLES[lang], voice, path)
        return path.read_bytes()


@router.get("/preview")
def preview(engine: str, lang: str, voice: str, job_id: str | None = None) -> Response:
    if voice not in catalog(engine, lang):
        raise HTTPException(422, "Wybierz głos dostępny dla tego języka.")
    try:
        content = preview_bytes(engine, lang, voice, job_id if engine == "xtts" else None)
        return Response(content, media_type="audio/mpeg")
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            502, "Próbka niedostępna. Sprawdź połączenie lub wybierz Piper."
        ) from exc


def render(job: Job, items: list[Segment], seg_id: int | None) -> None:
    root = storage.directory(job.job_id)
    engine = resolve_engine(job.engine or "edge-tts", job.target_lang or "pl", job.job_id)
    selected = [(i, s) for i, s in enumerate(items) if seg_id in (None, s.id)]
    # Use any remaining silence before speeding up the final utterance.
    last_padding = max(0.0 if job.video_id else 1.0, job.duration - items[-1].end)
    jobs.report(job, 1, "Generowanie głosu lektora…")
    # Keep the previous version intact until synthesis and mixing succeed.
    with TemporaryDirectory(dir=root) as temp:
        work = Path(temp)
        (work / "tts").mkdir()
        if hasattr(type(engine), "synthesize_wav"):
            synthesize, raw = engine.synthesize_wav, work / "raw.wav"
        else:
            synthesize, raw = engine.synthesize, work / "raw.mp3"
        for count, (index, s) in enumerate(selected, 1):
            voice = job.speaker_voices.get(s.speaker or 0, job.voice or "")
            synthesize(s.translated_text, voice, raw)
            s.tts_file = f"tts/seg_{s.id:04d}.mp3"
            timing.fit(
                items,
                index,
                raw,
                work / s.tts_file,
                job.max_tempo,
                last_padding=last_padding,
                pcm=(work / s.tts_file).with_suffix(".wav"),
            )
            jobs.report(job, max(1, int(90 * count / len(selected))))
        complete = all(s.tts_file for s in items)
        if complete:
            jobs.report(job, 92, "Składanie ścieżki lektora…")
            for s in items:
                if s.tts_file and not (work / s.tts_file).exists():
                    shutil.copyfile(root / s.tts_file, work / s.tts_file)
            timing.schedule(items, last_padding=last_padding)
            normalized = work / "dub.wav" if not job.video_id else None
            mixer.mix(items, work, job.duration, work / "dub.mp3", normalized=normalized)
            if normalized is not None:
                jobs.report(job, 97, "Łączenie lektora z oryginałem…")
                source = root / ("original" + Path(job.filename).suffix.lower())
                mixer.with_original(source, normalized, work / "mix.mp3")
        with storage.lock:
            jobs.check_cancelled(job)
            (root / "tts").mkdir(exist_ok=True)
            for _, s in selected:
                if s.tts_file:
                    (work / s.tts_file).replace(root / s.tts_file)
            if complete:
                if not job.video_id:
                    (work / "mix.mp3").replace(root / "mix.mp3")
                (work / "dub.mp3").replace(root / "dub.mp3")
            storage.write_segments(job.job_id, items)
            job.automatic = False
            job.stage = "done" if complete else "translated"
            jobs.report(
                job, 100, "Lektor jest gotowy." if complete else "Wygeneruj pozostałe fragmenty."
            )


@router.post("/jobs/{job_id}/draft")
def save_draft(job_id: str, edits: list[Edit]) -> DraftResult:
    with storage.lock:
        parent = jobs.available(job_id)
        items = storage.segments(job_id)
        if parent.stage != "done" or not items or not all(s.tts_file for s in items):
            raise HTTPException(409, "Nową wersję można zapisać po wygenerowaniu lektora.")
        original = [s.text for s in items]
        translated_changed = apply_edits(parent, items, edits)
        job = parent
        if translated_changed or original != [s.text for s in items]:
            with versions.new_version(parent, items) as job:
                job.stage = "translated" if translated_changed else "done"
                jobs.report(job, 100, "Zapisano nową wersję.")
        status = JobStatus(**job.model_dump(), title=history.title(job.job_id))
        return DraftResult(job=status, items=items)


def start(job_id: str, options: SpeechRequest, seg_id: int | None = None) -> dict[str, str]:
    with storage.lock:
        job = jobs.available(job_id)
        items = storage.segments(job_id)
        new_version = isinstance(options, RegenerateRequest)
        if new_version:
            if job.stage not in {"done", "translated"} or job.duration <= 0:
                raise HTTPException(409, "Wybierz gotowe lub przetłumaczone nagranie.")
            if options.edits is not None:
                apply_edits(job, items, options.edits)
        if not job.target_lang or not items or not all(s.translated_text.strip() for s in items):
            raise HTTPException(409, "Najpierw przetłumacz wszystkie segmenty.")
        if seg_id is not None and not any(s.id == seg_id for s in items):
            raise HTTPException(404, "Nie znaleziono segmentu.")
        engine = (
            options.engine or job.engine or ("matcha" if job.target_lang == "pl" else "edge-tts")
        )
        if job.video_id and engine == "xtts":
            raise HTTPException(422, "Klonowanie głosu wymaga własnego pliku audio.")
        allowed = catalog(engine, job.target_lang)
        voice = options.voice or (job.voice if job.voice in allowed else next(iter(allowed), None))
        if not voice or voice not in allowed:
            raise HTTPException(
                422, "Ten głos jest niedostępny. Zmień silnik lub wybierz inny głos."
            )
        mapping = options.speaker_voices
        if mapping is None:
            keep_mapping = engine == job.engine and (new_version or not options.voice)
            mapping = job.speaker_voices if keep_mapping else {}
        speakers = {s.speaker for s in items}
        if any(
            speaker not in speakers or value not in allowed for speaker, value in mapping.items()
        ):
            raise HTTPException(422, "Wybierz dostępny głos dla każdego mówcy.")
        job.speaker_voices = mapping
        job.engine = engine
        job.voice = voice
        job.max_tempo = options.max_tempo or job.max_tempo
        if new_version:
            for item in items:
                clear_audio(item)
            with versions.new_version(job, items) as child:
                jobs.submit(child, "synthesizing", lambda j: render(j, items, None))
                return {"job_id": child.job_id}
        jobs.submit(job, "synthesizing", lambda j: render(j, items, seg_id))
        return {"job_id": job_id}


@router.post("/jobs/{job_id}/tts", status_code=202)
def synthesize(job_id: str, options: SpeechRequest) -> dict[str, str]:
    return start(job_id, options)


@router.post("/jobs/{job_id}/regenerate", status_code=202)
def regenerate_project(job_id: str, options: RegenerateRequest | None = None) -> dict[str, str]:
    return start(job_id, options or RegenerateRequest())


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


def detect_speakers(job: Job) -> None:
    from .audio.speakers import diarize

    items = storage.segments(job.job_id)
    jobs.report(job, 1, "Rozpoznawanie mówców…")
    labels = diarize(
        storage.directory(job.job_id) / "normalized.wav", items, lambda p: jobs.report(job, p)
    )
    for segment, label in zip(items, labels, strict=True):
        segment.speaker = label
    storage.write_segments(job.job_id, items)
    job.speaker_voices = {}
    job.stage = "done" if all(s.tts_file for s in items) else "translated"
    jobs.report(job, 100, f"Liczba rozpoznanych mówców: {len(set(labels))}.")


@router.post("/jobs/{job_id}/diarize", status_code=202)
def analyze_speakers(job_id: str) -> dict[str, str]:
    with storage.lock:
        job = jobs.available(job_id)
        if job.video_id:
            raise HTTPException(422, "Rozpoznawanie mówców wymaga własnego pliku audio.")
        if not job.target_lang:
            raise HTTPException(409, "Najpierw wykonaj tłumaczenie.")
        jobs.submit(job, "synthesizing", detect_speakers)
    return {"job_id": job_id}
