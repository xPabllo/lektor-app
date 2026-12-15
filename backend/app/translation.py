from fastapi import APIRouter, HTTPException

from . import jobs, storage
from .models import LANGUAGES, Edit, Job, Segment, TranslationRequest
from .translate.base import get_translator, providers

router = APIRouter(prefix="/api")


@router.get("/languages")
def languages() -> list[dict[str, str]]:
    return [{"code": code, "name": label} for code, label in LANGUAGES.items()]


def clear_audio(s: Segment) -> None:
    s.tts_file = None
    s.tts_duration = 0
    s.tempo = 1
    s.overflow = False
    s.playback_start = None


def invalidate_track(job: Job) -> None:
    root = storage.directory(job.job_id)
    for filename in ("dub.mp3", "mix.mp3"):
        (root / filename).unlink(missing_ok=True)


def apply_edits(job: Job, items: list[Segment], edits: list[Edit]) -> bool:
    """Patch a detached snapshot and report whether its audio is stale. No file writes."""
    by_id = {s.id: s for s in items}
    changed = False
    if not edits or len({e.id for e in edits}) != len(edits):
        raise HTTPException(422, "Wybierz segmenty do poprawienia bez powtarzania ich numerów.")
    for patch in edits:
        s = by_id.get(patch.id)
        if not s:
            raise HTTPException(404, "Nie znaleziono segmentu.")
        if patch.start not in (None, s.start) or patch.end not in (None, s.end):
            raise HTTPException(422, "Nie można zmieniać czasu segmentów.")
        text = patch.text.strip() if patch.text is not None else s.text
        translated = (
            patch.translated_text.strip()
            if patch.translated_text is not None
            else s.translated_text
        )
        if not text or (s.translated_text and not translated):
            raise HTTPException(422, "Tekst segmentu nie może być pusty.")
        if s.text != text:
            s.text = text
            s.edited = True
        if s.translated_text != translated:
            s.translated_text = translated
            s.target_lang = job.target_lang or "pl"
            job.target_lang = s.target_lang
            s.edited = True
            clear_audio(s)
            changed = True
    return changed


@router.put("/jobs/{job_id}/segments")
def edit(job_id: str, edits: list[Edit]) -> list[Segment]:
    with storage.lock:
        job = jobs.available(job_id)
        items = storage.segments(job_id)
        if apply_edits(job, items, edits):
            invalidate_track(job)
        storage.write_segments(job_id, items)
        job.error = None
        job.stage = (
            "done"
            if all(s.tts_file for s in items)
            else "translated"
            if all(s.translated_text for s in items)
            else "transcribed"
        )
        jobs.report(job, 100, "Zapisano zmiany.")
        return items


def translate(job: Job, target: str, provider: str) -> None:
    items = storage.segments(job.job_id)
    source = job.source_lang or "en"
    jobs.report(job, 1, "Przygotowywanie tłumacza…")
    translator = get_translator(provider) if source != target else None
    jobs.report(job, 1, "Tłumaczenie segmentów…")
    for i, s in enumerate(items):
        previous = items[i - 1].text if i else ""
        following = items[i + 1].text if i + 1 < len(items) else ""
        text = (
            s.text
            if translator is None
            else translator.translate(s.text, source, target, previous, following)
        )
        if not text.strip():
            raise ValueError(f"Tłumacz zwrócił pusty tekst w segmencie {s.id}. Spróbuj ponownie.")
        s.translated_text = text.strip()
        s.target_lang = target
        clear_audio(s)
        jobs.report(job, max(1, int((i + 1) * 99 / len(items))))
    with storage.lock:
        job.engine = None
        job.voice = None
        job.speaker_voices = {}
        job.provider = provider
        job.target_lang = target
        invalidate_track(job)
        storage.write_segments(job.job_id, items)
        if not job.automatic:
            job.stage = "translated"
            jobs.report(job, 100, "Tłumaczenie jest gotowe.")


@router.post("/jobs/{job_id}/translate", status_code=202)
def start_translation(job_id: str, options: TranslationRequest) -> dict[str, str]:
    with storage.lock:
        job = jobs.available(job_id)
        provider = options.provider or providers()[0]
        if provider not in providers() or options.target_lang not in LANGUAGES:
            raise HTTPException(422, "Wybierz dostępny język i dostawcę tłumaczenia.")
        if not storage.segments(job_id):
            raise HTTPException(409, "Najpierw wykonaj transkrypcję.")
        jobs.submit(job, "translating", lambda j: translate(j, options.target_lang, provider))
        return {"job_id": job_id}


@router.post("/jobs/{job_id}/segments/{seg_id}/shorten")
def shorten_translation(job_id: str, seg_id: int) -> dict[str, str]:
    from .translate.openai_tr import shorten

    job = jobs.available(job_id)
    if "openai" not in providers():
        raise HTTPException(422, "Skracanie wymaga skonfigurowania OpenAI.")
    s = next((s for s in storage.segments(job_id) if s.id == seg_id), None)
    if not s or not s.translated_text or not job.target_lang:
        raise HTTPException(422, "Najpierw przetłumacz ten segment.")
    try:
        # Return a draft. The user can correct or discard it before saving.
        return {"translated_text": shorten(s.translated_text, job.target_lang)}
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc
