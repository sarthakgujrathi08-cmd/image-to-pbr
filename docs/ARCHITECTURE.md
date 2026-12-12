# Architecture

System overview for Image-to-PBR: the model, the offline training path, and the target
inference service described in `docs/PRD.md`. This document distinguishes what exists in
this checkout from what is planned.

## 1. High-level overview

```
                        ONLINE (inference)

  Browser / CLI                 FastAPI API                GPU worker
  +------------+   upload   +------------------+  enqueue  +-------------------+
  | web app    | ---------> | validate image   | --------> | PBR U-Net forward |
  | (three.js) |            | create job       |           | decode_maps()     |
  | or         | <--------- | return job id    | <-------- | 5 maps + preview  |
  | pbr.infer  |  maps/ZIP  | 1-hour retention |   maps    +-------------------+
  +------------+            +--------+---------+
                                     |
                                     v
                            +------------------+
                            | temp store (1h)  |
                            | ZIP + per-map    |
                            +------------------+

                        OFFLINE (training)

  MatSynth (HuggingFace)
        |
        v
  prepare_data.py  --->  data/*.npz  --->  train.py  --->  checkpoint
        |                                   ^   |
        | attribution                       |   v
        v                                   |  validation grids
  data/ATTRIBUTION.md                 renderer.py (GGX render-on-the-fly)

                        SHARED CODE

  model.py (PBRUNet, decode_maps) <----> renderer.py (render_material, lights)
```

## 2. Repository layout

What exists in this checkout:

```
PBR/
|-- docs/
|   |-- PRD.md
|   |-- MODEL_CARD.md
|   |-- ENGINE_IMPORT.md
|   |-- PRIVACY.md
|   |-- ARCHITECTURE.md
|   `-- ATTRIBUTION.md
|-- pbr/
|   |-- __init__.py        # version, MODEL_VERSION, MAP_NAMES
|   |-- model.py           # PBRUNet, ResNet34 encoder, decode_maps
|   `-- renderer.py        # GGX renderer, light sampling, relighting
|-- .gitignore
|-- LICENSE                # MIT
`-- README.md
```

Components referenced by the README and PRD but **not present in this checkout**:

```
pbr/prepare_data.py        # MatSynth streaming + .npz cache + attribution
pbr/train.py               # training loop, composite loss, validation grids
pbr/evaluate.py            # normal angular error, per-map L1, re-render error
pbr/infer.py               # CLI inference, ZIP export, Gradio demo
pbr/api/                   # FastAPI app, bounded queue, worker
web/                       # React + TypeScript + Vite + Tailwind
tests/                     # unit, API and e2e tests
data/                      # prepared .npz files (not committed)
runs/                      # checkpoints and validation grids (not committed)
```

## 3. Core modules

### `pbr/model.py`

- `ResNet34Encoder`: torchvision ResNet34 trunk. Optional ImageNet weights
  (`encoder_weights="imagenet"` or `None`). Returns skips at /2, /4, /8, /16, /32.
- `PBRUNet`: U-Net decoder with four `UpBlock`s (bilinear upsample, skip concatenation,
  two 3x3 convs). The head concatenates the full-resolution decoder output with the input
  image and produces 8 raw channels. Input is reflect-padded to a multiple of 32 and cropped
  back, so any resolution works.
- `decode_maps`: sigmoid on base color, roughness, metallic and height; tanh + unit-disk
  clamp on normal XY, with Z reconstructed and renormalized. OpenGL (+Y up).
- `count_parameters`: utility used by the module's `__main__` self-check.

### `pbr/renderer.py`

- GGX NDF, Smith-Schlick geometry, Schlick Fresnel, Lambertian diffuse, small ambient term.
- `render_material`: renders a map dictionary under a directional light; optionally perturbs
  the normal from the height map.
- `sample_lights`: upper-hemisphere directions, 50% flash-like near the camera axis.
- `render_from_raw`: decode network output and render it (used by the rendering loss).
- `relight_preview`: convenience relight for previews.

### `pbr/__init__.py`

Exports `MAP_NAMES = ("basecolor", "normal", "roughness", "metallic", "height")` and
`MODEL_VERSION = "pbr-unet-v1/1.0.0"`.

## 4. Request lifecycle (target service)

1. **Upload.** The client sends a multipart image to `POST /v1/materials` with options
   (size, DirectX). Accepted types are JPG, PNG and WebP up to 20 MB.
2. **Validation.** The API applies EXIF orientation, rejects oversized or undersized images
   (short side under 256 px), and creates a job id.
3. **Queue.** The job enters a bounded single-GPU queue. If the queue is full the API returns
   a clear "busy" response instead of hanging.
4. **Inference worker.** The worker resizes so the short side matches the requested size
   (default 512), runs `PBRUNet` in `torch.no_grad()`, decodes the 8 raw channels into five
   maps, and renders a relit preview.
5. **Maps.** Post-processing (normal strength, height scale, roughness bias, metallic clamp)
   is applied without re-running the model. The OpenGL/DirectX toggle flips the normal green
   channel at export.
6. **ZIP.** The results are written to temporary storage: five PNGs, `preview_relit.png` and
   a README with engine import settings. The client downloads the ZIP or individual maps.
7. **Expiry.** Uploads and results are deleted within 1 hour (see `docs/PRIVACY.md`).

Status endpoints: `GET /v1/materials/{id}`, `GET /v1/materials/{id}/{map}.png`,
`GET /v1/materials/{id}/download.zip`, `GET /healthz`.

## 5. Model versioning

- `MODEL_VERSION` in `pbr/__init__.py` identifies the model family and code version.
- Checkpoints are versioned files; the API loads one checkpoint per worker and reports its
  version through `/healthz` and every job response (PRD section 11.2).
- A fixed 50-photo regression suite is run against every new checkpoint before it is served.
- Responses include the model version so a downloaded material can be traced back to the
  model that produced it.
- The reference checkpoint distributed with the project has random weights and is for
  pipeline testing only; the real checkpoint comes from the training pipeline.

## 6. Training and data preparation

The offline path is independent of the API:

1. **Data preparation.** `pbr/prepare_data.py` streams a MatSynth subset from HuggingFace,
   verifies column names and normal convention, downscales materials to 512 px, and caches
   one `.npz` per material (base, normal, roughness, metallic, height as uint8). It also
   writes `data/ATTRIBUTION.md`. The 95/5 split is by material, never by crop.
2. **Training.** `pbr/train.py` samples cached materials, renders synthetic inputs with
   `pbr/renderer.py` on the fly, runs `PBRUNet`, decodes maps, and computes the composite
   loss (per-map L1 + normal cosine + rendering loss under two fresh lights).
3. **Validation and checkpointing.** Every 1,000 steps it writes a checkpoint and a
   validation grid to `runs/`. Best checkpoint is kept.
4. **Evaluation.** `pbr/evaluate.py` computes normal angular error, per-map L1 and re-render
   error on the validation split, plus the real-photo regression set.
5. **Deployment.** A evaluated checkpoint is copied into the inference image and registered
   as a model version.

## 7. Design principles

- Keep the model, renderer and map decoding in small importable modules so training,
  inference and the API share exactly the same code.
- Never re-run the model for cosmetic adjustments; post-process the maps instead.
- Separate uploads from training data. User images are transient; MatSynth is the only
  training source.
- Make conventions explicit: OpenGL internally, DirectX only at export, sRGB only for base
  color.
- Keep the reference checkpoint clearly labeled so nobody mistakes pipeline output for
  model quality.
