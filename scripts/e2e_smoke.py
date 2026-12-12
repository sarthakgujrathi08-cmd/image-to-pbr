"""End-to-end smoke test against a running Image-to-PBR API server.

Usage:
    uvicorn pbr.api.main:app --port 8000
    python scripts/e2e_smoke.py --base-url http://localhost:8000
"""

from __future__ import annotations

import argparse
import io
import time
import zipfile

import httpx
from PIL import Image


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--image", default="samples/brick-02.jpg")
    parser.add_argument("--size", type=int, default=256)
    args = parser.parse_args()

    with httpx.Client(base_url=args.base_url, timeout=120) as client:
        health = client.get("/healthz")
        health.raise_for_status()
        print("health:", health.json())

        web = client.get("/app/")
        print("/app/:", web.status_code, "Image-to-PBR" in web.text)

        with open(args.image, "rb") as fh:
            response = client.post(
                "/v1/materials",
                files={"file": (args.image, fh, "image/jpeg")},
                data={"size": str(args.size)},
            )
        response.raise_for_status()
        job = response.json()
        print("job:", job["id"], job["status"])

        for _ in range(240):
            job = client.get(f"/v1/materials/{job['id']}").json()
            if job["status"] in ("done", "error"):
                break
            time.sleep(0.25)
        print("final:", job["status"], job.get("error"))
        assert job["status"] == "done", job

        for name, url in job["maps"].items():
            img = Image.open(io.BytesIO(client.get(url).content))
            print(f"  {name}: {img.size} {img.mode}")

        names = sorted(zipfile.ZipFile(io.BytesIO(client.get(job["zip"]).content)).namelist())
        print("zip:", names)
        print("OK")


if __name__ == "__main__":
    main()
