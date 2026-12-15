"""Create a version from a detached snapshot while the caller holds storage.lock."""

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from . import history, storage
from .models import Job, Segment


def _audio_files(parent: Job, items: list[Segment]) -> Iterator[str]:
    if not parent.video_id:
        suffix = Path(parent.filename).suffix.lower()
        if suffix not in {".mp3", ".wav", ".m4a", ".ogg"}:
            raise HTTPException(409, "Nieprawidłowy format nagrania źródłowego.")
        yield "original" + suffix
        yield "normalized.wav"

    for item in items:
        if item.tts_file:
            name = f"tts/seg_{item.id:04d}.mp3"
            if item.tts_file != name:
                raise HTTPException(409, "Nieprawidłowa ścieżka nagrania segmentu.")
            yield name
    if items and all(item.tts_file for item in items):
        yield "dub.mp3"
        if not parent.video_id:
            yield "mix.mp3"


def _copy_audio(parent: Job, items: list[Segment], destination: Path) -> None:
    root = storage.directory(parent.job_id)
    expected = root.parent.resolve() / root.name
    if any(item.tts_file for item in items):
        (destination / "tts").mkdir()
    for name in _audio_files(parent, items):
        source = root / name
        if not source.is_file() or source.resolve() != expected / name:
            raise HTTPException(409, "Brak pliku audio w projekcie. Wygeneruj lektora ponownie.")
        target = destination / name
        # Inputs never change. Generated files are replaced atomically, never edited in place.
        try:
            target.hardlink_to(source)
        except OSError:
            with source.open("rb") as original, target.open("xb") as copy:
                shutil.copyfileobj(original, copy, length=1024 * 1024)


@contextmanager
def new_version(parent: Job, items: list[Segment]) -> Iterator[Job]:
    """Keep only audio referenced by the snapshot. The caller publishes the new job."""
    root_id = parent.root_id or parent.job_id
    child = parent.model_copy(
        deep=True,
        update={
            "job_id": uuid4().hex,
            "root_id": root_id,
            "parent_id": parent.job_id,
            "version": history.next_version(root_id),
            "automatic": False,
        },
    )
    destination = storage.directory(child.job_id)
    destination.mkdir()
    try:
        _copy_audio(parent, items, destination)
        storage.write_segments(child.job_id, items)
        yield child
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        history.discard(child.job_id)
        raise
