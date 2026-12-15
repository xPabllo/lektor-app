import os
import re
from pathlib import Path
from threading import RLock

from fastapi import HTTPException
from pydantic import TypeAdapter

from . import history
from .config import settings
from .export.srt import render_srt
from .export.txt import render_txt
from .models import Job, Segment

lock = RLock()
segment_list = TypeAdapter(list[Segment])


def directory(job_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}", job_id):
        raise HTTPException(404, "Nie znaleziono zadania.")
    return settings.data_dir / "jobs" / job_id


def atomic(path: Path, content: str) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content, encoding="utf-8")
    os.replace(temp, path)


def save(job: Job, *, index: bool = True) -> None:
    with lock:
        path = directory(job.job_id) / "job.json"
        atomic(path, job.model_dump_json(indent=2))
        if index:
            history.record(job, path)


def read(job_id: str) -> Job:
    with lock:
        path = directory(job_id) / "job.json"
        if not path.is_file():
            raise HTTPException(404, "Nie znaleziono zadania.")
        job = Job.model_validate_json(path.read_bytes())
        if job.job_id != job_id:
            raise HTTPException(404, "Nie znaleziono zadania.")
        return job


def segments(job_id: str) -> list[Segment]:
    with lock:
        read(job_id)
        path = directory(job_id) / "segments.json"
        if not path.exists():
            return []
        return segment_list.validate_json(path.read_bytes())


def write_segments(job_id: str, items: list[Segment]) -> None:
    with lock:
        root = directory(job_id)
        atomic(root / "segments.json", segment_list.dump_json(items, indent=2).decode())
        atomic(root / "original.srt", render_srt(items))
        atomic(root / "transcript.txt", render_txt(items))
        if all(s.translated_text for s in items):
            atomic(root / "translated.srt", render_srt(items, translated=True))
        else:
            (root / "translated.srt").unlink(missing_ok=True)
