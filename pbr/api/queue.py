"""Single-worker inference queue with a bounded backlog."""

from __future__ import annotations

import asyncio
import traceback
from pathlib import Path

from PIL import Image

from ..postprocess import MAP_NAMES, export_zip, save_maps
from .backend import Backend
from .store import JobStore


class InferenceQueue:
    """Runs one inference at a time in a worker thread (GPU friendly)."""

    def __init__(self, backend: Backend, store: JobStore, maxsize: int = 8) -> None:
        self.backend = backend
        self.store = store
        self._queue: asyncio.Queue[str] = asyncio.Queue(maxsize=maxsize)
        self._task: asyncio.Task | None = None
        self._stopping = False

    @property
    def depth(self) -> int:
        return self._queue.qsize()

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._worker(), name="pbr-inference-worker")

    async def stop(self) -> None:
        self._stopping = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None

    def submit(self, job_id: str) -> bool:
        try:
            self._queue.put_nowait(job_id)
            return True
        except asyncio.QueueFull:
            return False

    async def _worker(self) -> None:
        while not self._stopping:
            job_id = await self._queue.get()
            try:
                await self._process(job_id)
            except Exception as exc:  # noqa: BLE001 - keep the worker alive
                traceback.print_exc()
                self.store.update(job_id, status="error", error=str(exc))
            finally:
                self._queue.task_done()

    async def _process(self, job_id: str) -> None:
        record = self.store.get(job_id)
        if record is None:
            return
        self.store.update(job_id, status="processing")
        image = Image.open(record.source_path)
        image.load()
        result = await asyncio.to_thread(self.backend.infer, image, record.size, record.directx)
        maps = result["maps"]
        preview = result["preview"]
        files = {p.stem: p for p in save_maps(maps, record.dir)}
        preview_path = record.dir / "preview_relit.png"
        Image.fromarray(preview).save(preview_path)
        zip_path = export_zip(
            maps,
            record.dir / "download.zip",
            preview=preview,
            directx=record.directx,
            model_version=record.model_version,
        )
        self.store.update(
            job_id,
            status="done",
            files={k: v for k, v in files.items() if k in MAP_NAMES},
            preview=preview_path,
            zip_path=zip_path,
        )
