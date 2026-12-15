"""Local SQLite catalog. Job files remain authoritative for the editor and exports."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from .config import settings
from .models import Job

Source = Literal["all", "audio", "youtube"]


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(settings.data_dir / "history.sqlite3")) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                job_id TEXT PRIMARY KEY, root_id TEXT NOT NULL, parent_id TEXT,
                version INTEGER NOT NULL, filename TEXT NOT NULL, video_id TEXT,
                stage TEXT NOT NULL, title TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                UNIQUE (root_id, version)
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS newest ON projects(created_at DESC, job_id DESC)")
        yield db


def _index(db: sqlite3.Connection, job: Job, path: Path) -> None:
    stat = path.stat()
    modified = datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(timespec="microseconds")
    # job.json is replaced atomically. Use the directory birth time for legacy jobs.
    birth = getattr(path.parent.stat(), "st_birthtime", stat.st_mtime)
    created = datetime.fromtimestamp(min(birth, stat.st_mtime), UTC).isoformat(
        timespec="microseconds"
    )
    db.execute(
        """
        INSERT INTO projects (
            job_id, root_id, parent_id, version, filename, video_id, stage, title,
            created_at, updated_at
        ) VALUES (?,?,?,?,?,?,?,(SELECT title FROM projects WHERE job_id=?),?,?)
        ON CONFLICT(job_id) DO UPDATE SET
            filename = excluded.filename, video_id = excluded.video_id,
            stage = excluded.stage, updated_at = max(projects.updated_at, excluded.updated_at)
        WHERE projects.updated_at < excluded.updated_at OR projects.stage != excluded.stage
    """,
        (
            job.job_id,
            job.root_id or job.job_id,
            job.parent_id,
            job.version,
            job.filename,
            job.video_id,
            job.stage,
            job.parent_id,
            created,
            modified,
        ),
    )


def sync(records: list[tuple[Job, Path]]) -> None:
    """Import existing projects without modifying their media, titles or timestamps."""
    with connection() as db:
        ids = {job.job_id for job, _ in records}
        stale = [row for row in db.execute("SELECT job_id FROM projects") if row[0] not in ids]
        db.executemany("DELETE FROM projects WHERE job_id = ?", stale)
        for job, path in records:
            _index(db, job, path)


def record(job: Job, path: Path) -> None:
    with connection() as db:
        _index(db, job, path)


def discard(job_id: str) -> None:
    """Roll back an index entry if the new version could not be queued."""
    with connection() as db:
        db.execute("DELETE FROM projects WHERE job_id = ?", (job_id,))


def next_version(root_id: str) -> int:
    # Called under the same storage lock as the first save of the new version.
    with connection() as db:
        return db.execute(
            "SELECT COALESCE(MAX(version), 1) + 1 FROM projects WHERE root_id = ?", (root_id,)
        ).fetchone()[0]


def title(job_id: str) -> str | None:
    with connection() as db:
        row = db.execute("SELECT title FROM projects WHERE job_id = ?", (job_id,)).fetchone()
        return row[0] if row else None


def rename(job_id: str, name: str | None) -> None:
    with connection() as db:
        db.execute(
            "UPDATE projects SET title = ?, updated_at = ? WHERE job_id = ?",
            (name, datetime.now(UTC).isoformat(timespec="microseconds"), job_id),
        )


def search(q: str, source: Source, limit: int, offset: int) -> tuple[list[sqlite3.Row], int]:
    filters = []
    values = []
    if source != "all":
        filters.append("video_id IS NULL" if source == "audio" else "video_id IS NOT NULL")
    if query := q.strip().casefold():
        filters.append("""instr(fold(coalesce(title,'') || char(10) || filename || char(10)
            || coalesce(video_id,'') || char(10) || root_id || char(10) || job_id), ?) > 0""")
        values.append(query)
    where = " WHERE " + " AND ".join(filters) if filters else ""
    with connection() as db:
        # SQLite's built-in lower() only handles ASCII.
        db.create_function("fold", 1, str.casefold)
        total = db.execute("SELECT count(*) FROM projects" + where, values).fetchone()[0]
        rows = db.execute(
            "SELECT job_id, title, created_at, updated_at FROM projects"
            + where
            + " ORDER BY created_at DESC, job_id DESC LIMIT ? OFFSET ?",
            (*values, limit, offset),
        ).fetchall()
    return rows, total
