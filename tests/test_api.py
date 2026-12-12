"""API tests using the heuristic backend (no trained checkpoint needed)."""

from __future__ import annotations

import io
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from pbr.api.backend import HeuristicBackend
from pbr.api.main import create_app
from pbr.api.settings import Settings
from pbr.api.store import JobStore


def png_bytes(size: tuple[int, int] = (300, 300)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (120, 80, 40)).save(buf, format="PNG")
    return buf.getvalue()


def make_client(tmp_path: Path, **overrides) -> TestClient:
    defaults = dict(
        workdir=tmp_path / "api",
        retention_seconds=3600,
        rate_limit_per_minute=1000,
        cleanup_interval=3600,
        max_queue=4,
        default_size=256,
    )
    defaults.update(overrides)
    app = create_app(Settings(**defaults), backend=HeuristicBackend())
    return TestClient(app)


@pytest.fixture()
def client(tmp_path: Path):
    with make_client(tmp_path) as c:
        yield c


def wait_for_job(client: TestClient, job_id: str, timeout: float = 30.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        payload = client.get(f"/v1/materials/{job_id}").json()
        if payload["status"] in ("done", "error"):
            return payload
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish: {payload}")


def test_health(client: TestClient) -> None:
    r = client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "heuristic" in body["model_version"]


def test_upload_process_and_download(client: TestClient) -> None:
    r = client.post(
        "/v1/materials",
        files={"file": ("photo.png", png_bytes(), "image/png")},
        data={"size": "256"},
    )
    assert r.status_code == 202, r.text
    job = r.json()
    assert job["status"] in ("queued", "processing")
    done = wait_for_job(client, job["id"])
    assert done["status"] == "done", done
    assert set(done["maps"]) == {"basecolor", "normal", "roughness", "metallic", "height"}

    for name, url in done["maps"].items():
        resp = client.get(url)
        assert resp.status_code == 200
        assert resp.content[:8] == b"\x89PNG\r\n\x1a\n", name

    preview = client.get(done["preview"])
    assert preview.status_code == 200

    zipped = client.get(done["zip"])
    assert zipped.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zipped.content)) as zf:
        names = set(zf.namelist())
    assert {"basecolor.png", "normal.png", "roughness.png", "metallic.png", "height.png", "README.txt"} <= names


def test_invalid_uploads(client: TestClient) -> None:
    tiny = client.post("/v1/materials", files={"file": ("tiny.png", png_bytes((64, 64)), "image/png")})
    assert tiny.status_code == 400
    junk = client.post("/v1/materials", files={"file": ("x.txt", b"not an image", "text/plain")})
    assert junk.status_code == 415


def test_upload_too_large(tmp_path: Path) -> None:
    with make_client(tmp_path, max_upload_mb=1) as client:
        big = b"\x89PNG\r\n\x1a\n" + b"0" * (2 * 1024 * 1024)
        r = client.post("/v1/materials", files={"file": ("big.png", big, "image/png")})
        assert r.status_code == 413


def test_unknown_job(client: TestClient) -> None:
    assert client.get("/v1/materials/nope").status_code == 404


def test_queue_full(tmp_path: Path) -> None:
    class SlowBackend(HeuristicBackend):
        def infer(self, image, size, directx):
            time.sleep(0.6)
            return super().infer(image, size, directx)

    app = create_app(
        Settings(workdir=tmp_path / "api", max_queue=1, rate_limit_per_minute=1000, cleanup_interval=3600),
        backend=SlowBackend(),
    )
    with TestClient(app) as client:
        first = client.post("/v1/materials", files={"file": ("a.png", png_bytes(), "image/png")})
        assert first.status_code == 202
        time.sleep(0.05)  # let the worker pick the first job up
        second = client.post("/v1/materials", files={"file": ("b.png", png_bytes(), "image/png")})
        assert second.status_code == 202
        third = client.post("/v1/materials", files={"file": ("c.png", png_bytes(), "image/png")})
        assert third.status_code == 429
        wait_for_job(client, first.json()["id"])
        wait_for_job(client, second.json()["id"])


def test_rate_limit(tmp_path: Path) -> None:
    with make_client(tmp_path, rate_limit_per_minute=2) as client:
        assert client.get("/").status_code == 200
        assert client.get("/").status_code == 200
        assert client.get("/").status_code == 429
        # /healthz is exempt
        assert client.get("/healthz").status_code == 200


def test_store_retention(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs", retention_seconds=10)
    record = store.create(b"x", ".png", "test", 256, False)
    store.update(record.id, status="done")
    assert store.cleanup(now=record.created_at + 5) == []
    removed = store.cleanup(now=record.created_at + 11)
    assert removed == [record.id]
    assert not record.dir.exists()
    assert store.get(record.id) is None
