"""FastAPI application factory and endpoints.

Endpoints
    POST /v1/materials              multipart upload -> job
    GET  /v1/materials/{id}         job status
    GET  /v1/materials/{id}/{map}.png
    GET  /v1/materials/{id}/preview.png
    GET  /v1/materials/{id}/download.zip
    GET  /healthz
"""

from __future__ import annotations

import asyncio
import io
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from .. import __version__
from ..postprocess import MAP_NAMES
from .backend import Backend, create_backend
from .queue import InferenceQueue
from .settings import Settings
from .store import JobRecord, JobStore

ALLOWED_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
Image.MAX_IMAGE_PIXELS = 64_000_000


class JobResponse(BaseModel):
    id: str
    status: str
    model_version: str
    created_at: float
    size: int
    directx: bool
    maps: dict[str, str] | None = None
    preview: str | None = None
    zip: str | None = None
    error: str | None = None


def job_to_response(record: JobRecord) -> JobResponse:
    base = f"/v1/materials/{record.id}"
    maps = {name: f"{base}/{name}.png" for name in MAP_NAMES if name in record.files} or None
    return JobResponse(
        id=record.id,
        status=record.status,
        model_version=record.model_version,
        created_at=record.created_at,
        size=record.size,
        directx=record.directx,
        maps=maps,
        preview=f"{base}/preview.png" if record.preview else None,
        zip=f"{base}/download.zip" if record.zip_path else None,
        error=record.error,
    )


def validate_image(contents: bytes, max_mb: int, min_side: int) -> str:
    """Sniff the image type and dimensions; return the file suffix."""
    if len(contents) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"Image is larger than {max_mb} MB")
    try:
        probe = Image.open(io.BytesIO(contents))
        probe.verify()
        img = Image.open(io.BytesIO(contents))
        fmt = img.format
        width, height = img.size
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
        raise HTTPException(status_code=415, detail="Unsupported or corrupt image (use JPG, PNG or WebP)")
    if fmt not in ALLOWED_FORMATS:
        raise HTTPException(status_code=415, detail=f"Unsupported format {fmt}; use JPG, PNG or WebP")
    if min(width, height) < min_side:
        raise HTTPException(status_code=400, detail=f"Image too small ({width}x{height}); short side must be >= {min_side}px")
    return ALLOWED_FORMATS[fmt]


def clamp_size(size: int) -> int:
    size = max(256, min(2048, int(size)))
    return max(256, int(round(size / 32)) * 32)


def create_app(settings: Settings | None = None, backend: Backend | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store = JobStore(settings.workdir, settings.retention_seconds)
        active_backend = backend or create_backend(settings.checkpoint, settings.device)
        queue = InferenceQueue(active_backend, store, settings.max_queue)
        queue.start()

        async def cleanup_loop() -> None:
            while True:
                await asyncio.sleep(settings.cleanup_interval)
                store.cleanup()

        cleanup_task = asyncio.create_task(cleanup_loop(), name="pbr-cleanup")
        app.state.settings = settings
        app.state.store = store
        app.state.queue = queue
        app.state.backend = active_backend
        try:
            yield
        finally:
            cleanup_task.cancel()
            await queue.stop()

    app = FastAPI(
        title="Image-to-PBR API",
        version=__version__,
        description="Turn a single photo into PBR texture maps.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    hits: dict[str, deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        if request.url.path == "/healthz" or settings.rate_limit_per_minute <= 0:
            return await call_next(request)
        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window = hits[ip]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= settings.rate_limit_per_minute:
            return JSONResponse({"detail": "Rate limit exceeded, retry in a minute"}, status_code=429)
        window.append(now)
        return await call_next(request)

    @app.get("/healthz")
    async def healthz(request: Request) -> dict[str, Any]:
        return {
            "status": "ok",
            "model_version": request.app.state.backend.model_version,
            "queue_depth": request.app.state.queue.depth,
            "jobs": len(request.app.state.store),
            "version": __version__,
        }

    @app.post("/v1/materials", response_model=JobResponse, status_code=202)
    async def create_material(
        request: Request,
        file: UploadFile = File(...),
        size: int = Form(settings.default_size),
        directx: bool = Form(False),
    ) -> JobResponse:
        contents = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
        suffix = validate_image(contents, settings.max_upload_mb, settings.min_short_side)
        record = request.app.state.store.create(
            contents, suffix, request.app.state.backend.model_version, clamp_size(size), directx
        )
        if not request.app.state.queue.submit(record.id):
            request.app.state.store.remove(record.id)
            raise HTTPException(status_code=429, detail="Server busy, try again shortly")
        record = request.app.state.store.get(record.id) or record
        return job_to_response(record)

    def get_job(request: Request, job_id: str) -> JobRecord:
        record = request.app.state.store.get(job_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Job not found or expired")
        return record

    @app.get("/v1/materials/{job_id}", response_model=JobResponse)
    async def get_material(request: Request, job_id: str) -> JobResponse:
        return job_to_response(get_job(request, job_id))

    @app.get("/v1/materials/{job_id}/{map_name}.png")
    async def get_map(request: Request, job_id: str, map_name: str) -> FileResponse:
        record = get_job(request, job_id)
        if map_name == "preview":
            path = record.preview
        elif map_name in MAP_NAMES:
            path = record.files.get(map_name)
        else:
            raise HTTPException(status_code=404, detail=f"Unknown map {map_name}")
        if not path or not Path(path).exists():
            raise HTTPException(status_code=404, detail="Map not ready")
        return FileResponse(path, media_type="image/png")

    @app.get("/v1/materials/{job_id}/download.zip")
    async def download_zip(request: Request, job_id: str) -> FileResponse:
        record = get_job(request, job_id)
        if not record.zip_path or not record.zip_path.exists():
            raise HTTPException(status_code=404, detail="ZIP not ready")
        return FileResponse(record.zip_path, media_type="application/zip", filename=f"material-{job_id}.zip")

    @app.get("/")
    async def root() -> dict[str, str]:
        return {"name": "Image-to-PBR API", "docs": "/docs", "health": "/healthz"}

    web_dist = Path(__file__).resolve().parents[2] / "web" / "dist"
    if web_dist.exists():
        app.mount("/app", StaticFiles(directory=web_dist, html=True), name="web")

    return app


app = create_app()
