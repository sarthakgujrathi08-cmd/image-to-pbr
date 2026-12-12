"""In-memory job store with on-disk artifacts and TTL retention."""

from __future__ import annotations

import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

STATUSES = ("queued", "processing", "done", "error")


@dataclass
class JobRecord:
    id: str
    status: str
    created_at: float
    updated_at: float
    model_version: str
    size: int
    directx: bool
    source_path: Path
    files: dict[str, Path] = field(default_factory=dict)
    preview: Path | None = None
    zip_path: Path | None = None
    error: str | None = None

    @property
    def dir(self) -> Path:
        return self.source_path.parent


class JobStore:
    """Thread-safe job registry; expired jobs are deleted from disk."""

    def __init__(self, root: Path, retention_seconds: float = 3600.0) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.retention = retention_seconds
        self._jobs: dict[str, JobRecord] = {}
        self._lock = threading.Lock()

    def create(self, contents: bytes, suffix: str, model_version: str, size: int, directx: bool) -> JobRecord:
        job_id = uuid.uuid4().hex
        job_dir = self.root / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        source = job_dir / f"source{suffix}"
        source.write_bytes(contents)
        now = time.time()
        record = JobRecord(
            id=job_id,
            status="queued",
            created_at=now,
            updated_at=now,
            model_version=model_version,
            size=size,
            directx=directx,
            source_path=source,
        )
        with self._lock:
            self._jobs[job_id] = record
        return record

    def get(self, job_id: str) -> JobRecord | None:
        with self._lock:
            return self._jobs.get(job_id)

    def update(self, job_id: str, **changes) -> JobRecord | None:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return None
            for key, value in changes.items():
                setattr(record, key, value)
            record.updated_at = time.time()
            return record

    def cleanup(self, now: float | None = None) -> list[str]:
        now = time.time() if now is None else now
        removed: list[str] = []
        with self._lock:
            for job_id, record in list(self._jobs.items()):
                if now - record.created_at > self.retention and record.status in ("done", "error"):
                    shutil.rmtree(record.dir, ignore_errors=True)
                    del self._jobs[job_id]
                    removed.append(job_id)
        return removed

    def remove(self, job_id: str) -> None:
        with self._lock:
            record = self._jobs.pop(job_id, None)
        if record is not None:
            shutil.rmtree(record.dir, ignore_errors=True)

    def __len__(self) -> int:
        with self._lock:
            return len(self._jobs)
