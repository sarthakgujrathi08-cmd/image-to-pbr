# Image-to-PBR HTTP API

FastAPI service that turns an uploaded photo into PBR maps. Interactive docs
are served at `/docs` when the service runs.

# Run

```bash
uvicorn pbr.api.main:app --host 0.0.0.0 --port 8000
```

Environment variables : 

| Variable | Default | Meaning |
| --- | --- | --- |
| `PBR_CHECKPOINT` | unset | Path to `model.pt`. Without it the service uses the heuristic backend so it still works. |
| `PBR_DEVICE` | `auto` | `auto`, `cpu` or `cuda` |
| `PBR_WORKDIR` | temp dir | Where job artifacts are written |
| `PBR_MAX_QUEUE` | `8` | Bounded inference backlog |
| `PBR_RETENTION_SECONDS` | `3600` | Results are deleted after this |
| `PBR_MAX_UPLOAD_MB` | `20` | Upload limit |
| `PBR_RATE_LIMIT` | `60` | Requests per minute per IP |
| `PBR_DEFAULT_SIZE` | `512` | Default short-side inference size |

## Endpoints

### `POST /v1/materials`

Multipart upload.

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `file` | file | required | JPG, PNG or WebP, <= 20 MB, short side >= 256 px |
| `size` | int | 512 | Short side of the processed image, clamped to 256-2048 and a multiple of 32 |
| `directx` | bool | false | Export DirectX-style normals (green inverted) |

`202 Accepted`:

```json
{
  "id": "6f1c...",
  "status": "queued",
  "model_version": "pbr-unet-v1/1.0.0",
  "created_at": 1765500000.0,
  "size": 512,
  "directx": false,
  "maps": null,
  "preview": null,
  "zip": null,
  "error": null
}
```

Errors: `400` image too small, `413` too large, `415` unsupported/corrupt,
`429` queue full or rate limited (retry shortly).

### `GET /v1/materials/{id}`

Returns the same object. `status` is one of `queued`, `processing`, `done`,
`error`. When done, `maps` holds the five map URLs and `zip` the download URL.
Unknown or expired ids return `404`.

### `GET /v1/materials/{id}/{map}.png`

`map` is one of `basecolor`, `normal`, `roughness`, `metallic`, `height`, or
`preview`. Returns `image/png` or `404` if the job is not ready.

### `GET /v1/materials/{id}/download.zip`

ZIP with the five maps, `preview_relit.png` and a `README.txt` describing
engine import settings.

### `GET /healthz`

```json
{ "status": "ok", "model_version": "heuristic-v1 (no checkpoint)", "queue_depth": 0, "jobs": 0, "version": "1.0.0" }
```

## Behavior

- One inference worker; jobs beyond `PBR_MAX_QUEUE` are rejected with `429`.
- Results (maps, preview, ZIP, source image) live in `PBR_WORKDIR/{job_id}` and
  are deleted after `PBR_RETENTION_SECONDS` (default 1 hour).
- Uploaded images are validated by content sniffing (PIL), with a
  decompression-bomb pixel cap; nothing is executed.
- No image content is logged.

## Example

```bash
curl -F "file=@samples/brick-02.jpg" -F "size=512" http://localhost:8000/v1/materials
curl http://localhost:8000/v1/materials/<id>
curl -o material.zip http://localhost:8000/v1/materials/<id>/download.zip
```
