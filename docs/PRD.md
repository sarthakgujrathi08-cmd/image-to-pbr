# PRD: Image-to-PBR Texture Generator

**Status:** Draft v1 · **Date:** December 12, 2026 · **Owner:** TBD

## 1. Summary

Image-to-PBR is a tool that turns a single photograph of a surface (tree bark, brick, fabric, concrete, metal plate) into a set of physically based rendering (PBR) texture maps: base color, normal, roughness, metallic and height. A user uploads a photo in a web app, previews the material on a 3D object, and downloads the maps in a format ready for Blender, Unity, Unreal or Substance.

The core is an ML model (a U-Net with a pretrained ResNet34 encoder) trained on the MatSynth dataset. Training inputs are synthesized by rendering MatSynth materials with a differentiable GGX shader, so no paired photo data is needed.

## 2. Problem and Opportunity

Creating PBR materials from scratch takes a skilled artist anywhere from tens of minutes to hours per material. Photogrammetry and scanner rigs are expensive. Existing AI tools (e.g. Substance Sampler, Adobe image-to-material) are bundled in paid suites. Indie game developers, 3D hobbyists and archviz artists want a fast, lightweight way to turn a phone photo into a usable material.

**Opportunity:** a focused tool that does one thing well, with open weights trained on a permissively licensed dataset.

## 3. Goals and Non-Goals

### Goals

- G1. Produce five PBR maps (base color, normal, roughness, metallic, height) from one photo in under 5 seconds on a consumer GPU.
- G2. Maps are physically plausible: re-rendering them under new lighting looks natural and consistent with the input.
- G3. A web app where a first-time user can upload a photo and download a working material in under one minute, with no account.
- G4. Output follows common engine conventions, with a switch between OpenGL and DirectX normals.
- G5. A reproducible training pipeline on a single dataset (MatSynth) that a developer can run in one day on one GPU.

### Non-Goals (v1)

- Generating node-based procedural materials (Substance/Blender graphs).
- Multi-image or photometric-stereo capture.
- Photos with strong perspective, heavy cast shadows or cluttered 3D scenes (best-effort only).
- Guaranteed seamless tiling (planned for v1.1).
- Ambient occlusion and displacement beyond the height map (AO is v1.1).
- User accounts, billing, team features or a public material library.

## 4. Target Users

| Persona | Need | Success looks like |
| --- | --- | --- |
| Indie game developer | Quick materials for prototypes and small games | Drops maps into Unity/Unreal without edits |
| 3D hobbyist / Blender artist | Turn photos into materials for scenes | Maps load via a Principled BSDF with minimal setup |
| Archviz / product designer | Match a real surface (wood, stone) in a render | Result looks recognizably like the source |
| ML practitioner | Reproduce and extend the model | Clean code, documented training, open checkpoint |

## 5. User Stories

1. As a user, I upload a photo of tree bark and receive base color, normal, roughness, metallic and height maps.
2. As a user, I preview the material on a sphere, plane or cube with adjustable lighting so I can judge quality before downloading.
3. As a user, I toggle OpenGL / DirectX normals to match my engine.
4. As a user, I download all maps as a ZIP, or one map as a PNG.
5. As a user, I adjust output resolution and basic corrections (e.g. height strength, roughness bias) without re-running the model.
6. As a developer, I run the model from a CLI or HTTP API on my own machine.
7. As an ML practitioner, I retrain the model from a single command after downloading the dataset.

## 6. Scope

### In scope for v1

- ML model, training pipeline, evaluation scripts.
- Inference service (CLI and HTTP API).
- Web app: upload, results, 3D preview, export.
- Documentation and model card.

### Out of scope for v1

See non-goals above.

## 7. System Overview

```
Browser (web app)
   | upload image (PNG/JPG)
   v
API server (FastAPI)  --->  Inference worker (PyTorch, GPU)
   |                            |
   |<--- 5 maps + preview ------+
   v
Browser: 3D preview (three.js) + downloads

Offline: MatSynth -> prepare_data -> train (GGX render-on-the-fly) -> checkpoint
```

The v0 prototype (already written) consists of `common.py` (model and renderer), `prepare_data.py`, `train.py` and `infer.py` (CLI plus a Gradio demo). This PRD describes the productized version.

## 8. ML Model Requirements

### 8.1 Task definition

Single-image SVBRDF estimation: given an RGB photo of a roughly fronto-parallel surface, predict spatially varying material properties.

### 8.2 Outputs

| Map | Channels | Range / encoding | Notes |
| --- | --- | --- | --- |
| Base color | 3 | sRGB \[0,1\] | Albedo without lighting; inherently ambiguous from one photo |
| Normal | 3 | Unit vector, stored as (n+1)/2 | Network predicts XY, Z is reconstructed; OpenGL (+Y) internally |
| Roughness | 1 | \[0,1\] | Expected to be softer and more averaged than ground truth |
| Metallic | 1 | \[0,1\] | Mostly near 0 for natural materials |
| Height | 1 | \[0,1\] | 8-bit in v1; may band on smooth surfaces |

Total raw network outputs: 8 channels (3 + 2 + 1 + 1 + 1).

### 8.3 Architecture

- U-Net with a ResNet34 encoder pretrained on ImageNet.
- Decoder: four upsampling blocks with skip connections plus a final full-resolution block that uses the (normalized) input image.
- Heads: sigmoid for base color, roughness, metallic and height; tanh plus length clamping for normal XY, with Z reconstructed and the vector re-normalized.
- Input: RGB, any size that is a multiple of 32 (inputs are reflect-padded and cropped back).
- Parameter count: roughly 25M. Fully convolutional so it can run on any resolution.

### 8.2 Training data

| Item | Decision |
| --- | --- |
| Dataset | MatSynth only (gvecchio/MatSynth on HuggingFace), CC0 / CC-BY materials |
| Subset for v1 | 800 to 4,000 materials, downscaled from 4K to 512 px |
| Cached format | One .npz per material: base(3), normal(3), roughness, metallic, height as uint8 |
| Split | 95% train / 5% validation, split by material (never by crop) |
| Attribution | CC-BY materials require credit; the model card must list this |

**Open data risks:** MatSynth column names and normal convention must be verified at the start of the project (see Section 15). Categories should be inspected for balance (e.g. few bark materials would hurt the headline use case).

### 8.3 Synthetic input generation

MatSynth contains maps, not photos. Inputs are rendered on the GPU at every step:

- Cook-Torrance GGX BRDF, Schlick Fresnel, Smith-Schlick geometry term, Lambertian diffuse.
- Flat tile viewed top-down; point light with random position and height. Half of samples are flash-like (near the camera axis), half are wide-angle.
- Augmentation: exposure 0.6 to 1.3, per-channel white-balance jitter, Gaussian noise, random crop (256 to full) resized to 256, horizontal and vertical flips with correct normal sign changes.

**Known gap:** synthetic renders are cleaner than real photos (no lens blur, JPEG artifacts, shadows, perspective). v1.1 adds augmentation for blur, compression and vignetting; a small set of real photos is used for qualitative checks only.

### 8.4 Loss function

Total loss is the sum of:

1. L1 on base color, roughness (0.5 weight), metallic (0.5), height.
2. L1 on normal XYZ plus 0.5 times cosine loss.
3. Rendering loss: render predicted and ground-truth maps under two fresh random lights and take the L1 difference. This enforces physical consistency between maps.

### 8.5 Training recipe

- Optimizer AdamW, lr 2e-4 with one-cycle schedule, weight decay 1e-4, gradient clipping at 1.0.
- Batch size 16, 256x256 crops, bfloat16 autocast, 15,000 steps (about 3 to 5 hours on a 4090/A100-class GPU).
- Checkpoint and validation image grid every 1,000 steps.
- Seeded and logged so runs are reproducible.

### 8.6 Evaluation

| Metric | Target (v1) | Method |
| --- | --- | --- |
| Normal mean angular error | under 15 degrees | Validation set |
| Base color L1 | under 0.06 | Validation set |
| Roughness L1 | under 0.12 | Validation set |
| Height L1 | under 0.08 | Validation set |
| Re-render L1 under new lights | under 0.05 | Validation set, 8 lights per material |
| Perceptual quality (bark, brick, wood, fabric, concrete) | 7 of 10 reviewers rate "usable" | Manual review of 50 real photos |

These targets are initial hypotheses and should be recalibrated after the first full training run.

A fixed set of 50 real phone photos across 10 material categories serves as the regression suite for every model version.

### 8.7 Model risks and mitigations

- **Albedo vs lighting ambiguity:** shadows and highlights get baked into base color. Mitigation: flash-like lighting bias in training; v1.1 adds shadow-removal augmentation.
- **Roughness and metallic ambiguity:** predictions will be soft. Mitigation: expose a roughness bias and contrast slider in the UI.
- **Domain gap (synthetic to real):** see 8.3.
- **Small data:** 4K materials limits generalization. Mitigation: random scale and crop, flips, light diversity.
- **Normal convention mismatch:** silently corrupts training. Mitigation: unit test that renders a known bump map and checks lighting direction.

## 9. PBR Output Requirements

### 9.1 Map conventions

| Map | File name | Bit depth | Color space |
| --- | --- | --- | --- |
| Base color | `basecolor.png` | 8-bit RGB | sRGB |
| Normal | `normal.png` | 8-bit RGB | Linear (non-color) |
| Roughness | `roughness.png` | 8-bit gray | Linear |
| Metallic | `metallic.png` | 8-bit gray | Linear |
| Height | `height.png` | 8-bit gray (16-bit in v1.1) | Linear |

- Default normal format is OpenGL (+Y up), the Blender and Unity convention. A toggle exports DirectX (green inverted) for Unreal and others.
- Optional channel-packed export (ORM: AO/Roughness/Metallic) for Unreal and glTF in v1.1.
- A relit preview image (`preview_relit.png`) is included in the ZIP.

### 9.2 Post-processing (non-destructive, client or server side)

- Normal strength multiplier (0.0 to 2.0).
- Height contrast and scale.
- Roughness bias and contrast.
- Metallic clamp (force to zero for non-metals, default on for organic materials).
- Resolution: native output matches the processed input (default shorter side 512); upscale to 1K/2K with a lightweight bicubic or optional super-resolution step (v1.1).

### 9.3 Engine compatibility

Outputs must load correctly, without manual remapping beyond channel assignment, in Blender (Principled BSDF), Unity (HDRP/URP Lit), Unreal (as ORM or separate maps) and three.js/glTF. A short README in each ZIP states the settings.

## 10. Web App Requirements

### 10.1 Pages and flow

1. **Landing / upload:** drag-and-drop or file picker, plus camera capture on mobile. Accepts JPG, PNG, WebP up to 20 MB. Includes sample images for one-click demos.
2. **Processing:** progress state with estimated time; cancel button.
3. **Results:** all maps shown side by side with the 3D preview.
4. **Export:** ZIP download and per-map download.

### 10.2 Results screen layout

- **Left:** original photo and a gallery of the five maps. Click a map to enlarge; hover compares it to the original.
- **Center:** 3D preview (three.js) with sphere, plane, cube and cylinder meshes. Orbit controls, adjustable light direction and intensity, and environment map selector.
- **Right panel:** adjustment sliders (normal strength, height scale, roughness bias, metallic clamp), normal format toggle (OpenGL / DirectX), tiling preview (1x1, 2x2, 4x4), and export buttons.

### 10.3 UI functional requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| UI-1 | Upload via drag-and-drop, file picker, paste, and mobile camera | P0 |
| UI-2 | Client-side validation of type and size with clear error messages | P0 |
| UI-3 | Optional crop tool to select the surface region before processing | P0 |
| UI-4 | Display five maps with labels and individual download | P0 |
| UI-5 | 3D preview with real-time slider updates (no server round trip) | P0 |
| UI-6 | OpenGL/DirectX toggle that updates the preview and exports | P0 |
| UI-7 | ZIP export containing all maps, preview image and README | P0 |
| UI-8 | Tiling preview to reveal visible seams | P1 |
| UI-9 | Before/after slider between photo and relit render | P2 |
| UI-10 | Dark and light themes; keyboard accessible controls; responsive layout down to 360 px | P1 |
| UI-11 | Session history of the last 10 results held in browser storage | P2 |
| UI-12 | Regenerate with a different resolution without re-uploading | P1 |

### 10.4 UX details

- First result within 5 seconds of upload on the target GPU; show a skeleton loader while waiting.
- Clear failure states: unsupported file, image too small (under 256 px), model busy, server error with retry.
- A "Best results" tip panel: shoot straight-on, soft diffuse light, avoid shadows, fill the frame with the surface.
- No account required. Images are not stored after the session (see Privacy).

### 10.5 Frontend stack (recommended)

- React with TypeScript, Vite, Tailwind CSS.
- three.js (via react-three-fiber) for the preview; PBR shading with MeshStandardMaterial or MeshPhysicalMaterial, with the normal map flipped on the client for DirectX.
- JSZip for client-side ZIP creation.
- Slider adjustments applied as shader uniforms or canvas operations, so the model is not re-run.

## 11. API and Backend Requirements

### 11.1 Endpoints (FastAPI)

| Method | Path | Description |
| --- | --- | --- |
| POST | `/v1/materials` | Multipart image upload with options (size, directx). Returns job ID or, for fast jobs, maps directly |
| GET | `/v1/materials/{id}` | Job status and links to maps |
| GET | `/v1/materials/{id}/{map}.png` | One map |
| GET | `/v1/materials/{id}/download.zip` | All maps |
| GET | `/healthz` | Health and model version |

### 11.2 Behavior

- Image decoding with EXIF orientation applied; reject files over 20 MB or under 256 px on the short side.
- Resize so the short side equals the requested size (default 512), run the model, return maps cropped to the original aspect.
- Single GPU worker with a request queue; batching optional. Max queue length with a clear "busy" response.
- Results held for 1 hour (or until the session ends), then deleted.
- Versioned model checkpoints; responses include the model version.

### 11.3 CLI

`python infer.py photo.jpg --ckpt runs/model.pt --out out_dir [--size 512] [--directx]` writes the five maps and a relit preview. A `--ui` flag launches a Gradio demo (retained as the dev UI).

## 12. Non-Functional Requirements

| Area | Requirement |
| --- | --- |
| Performance | Under 5 s per 512 px image on an RTX 4090-class GPU; under 60 s on CPU as a fallback |
| Throughput | At least 10 requests/min per GPU at 512 px |
| Availability | 99% for the hosted app (best effort at launch) |
| Memory | Under 6 GB VRAM at 1024 px inference |
| Privacy | Uploaded images processed in memory or temp storage, deleted within 1 hour, never used for training without explicit opt-in; no third-party trackers |
| Security | File type sniffing, decompression-bomb limits, rate limiting, no execution of uploaded content |
| Accessibility | WCAG 2.1 AA for the web app; all controls keyboard operable; alt text on result maps |
| Browser support | Latest two versions of Chrome, Firefox, Safari, Edge; WebGL2 required for the 3D preview |
| Observability | Request latency, queue depth, error rates and model version logged; no image content in logs |
| Licensing | Dataset licenses (CC0 / CC-BY) respected and attributed; code under a permissive license; model card published |

## 13. Success Metrics

### Model metrics

See Section 8.6.

### Product metrics (first 90 days after launch)

| Metric | Target |
| --- | --- |
| Upload-to-download completion rate | 50% or higher |
| Median time from upload to first result | under 6 s |
| Users rating result "good enough to use" (in-app thumbs) | 60% or higher |
| Return users within 30 days | 25% or higher |
| Error rate (failed jobs) | under 2% |

## 14. Milestones

| Milestone | Scope | Estimated time |
| --- | --- | --- |
| M0: Prototype | Data prep, training, CLI and Gradio demo (code exists, needs a first full run) | 1 to 2 days |
| M1: Model v1 | Verified data conventions, full training run, evaluation suite and 50-photo regression set | 1 week |
| M2: API | FastAPI service, queueing, model versioning, Docker image | 1 week |
| M3: Web app alpha | Upload, results, 3D preview, ZIP export | 2 weeks |
| M4: Beta | Adjustment sliders, tiling preview, accessibility pass, privacy policy, model card | 2 weeks |
| M5: v1.1 | Seamless tiling, AO map, 16-bit height, ORM export, real-photo augmentations | 3 to 4 weeks |

## 15. Risks and Open Questions

### Risks

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Output quality on real photos disappoints due to the synthetic-to-real gap | High | High | Realistic augmentations, regression suite, early user testing, optional fine-tune on a small captured set later |
| MatSynth download size and speed (4K images) | Medium | Medium | Stream and downscale a subset; cache; check for lower-resolution variants |
| Normal map convention error | Medium | High | Unit test with known bump; visual check in the relit preview |
| GPU hosting cost | Medium | Medium | Small model, queueing, CPU fallback, optional client-side ONNX/WebGPU inference as a later option |
| Users upload photos of faces or other personal data | Low | Medium | Short retention, no training on uploads, clear privacy copy |
| Dataset license attribution mistakes | Low | Medium | Automated attribution list generated from dataset metadata |

### Open questions

1. What are the exact MatSynth column names, and is the normal map OpenGL or DirectX? (Verify in M1.)
2. Is the category mix in MatSynth sufficient for bark and organic surfaces, or should the sampler be reweighted?
3. Hosted service, downloadable app, or both? This affects the inference stack (server GPU vs ONNX in the browser).
4. Should the project support commercial use of outputs? Confirm with each dataset's license terms.
5. Is seamless tiling required for the first public release, or acceptable as v1.1?
6. Do we want an optional higher-quality diffusion-based mode later, and what latency would be acceptable for it?

## 16. Future Roadmap

- Seamless tileable output (circular padding and offset blending).
- AO, opacity and emissive maps.
- Diffusion-based refinement for higher detail, and 2K/4K output via super-resolution.
- Perspective rectification and shadow removal as pre-processing.
- Blender add-on and Unity/Unreal plugins that call the API.
- Image-to-procedural-graph (Substance/Blender node parameters) as a research track.
- Optional fine-tuning on user-provided or licensed real material captures.

## 17. Appendix: Current Prototype Files

| File | Purpose |
| --- | --- |
| `common.py` | U-Net model, map decoding, GGX renderer, light sampling |
| `prepare_data.py` | Streams a MatSynth subset, downscales to 512 px, caches as .npz |
| `train.py` | Training loop with on-the-fly input rendering, composite loss, validation grids |
| `infer.py` | CLI inference, relit preview, Gradio demo |
| `requirements.txt` | Python dependencies |

The prototype compiles but has not yet been run end to end; M1 begins with a smoke test on a small data subset.

## 18. Execution Phases

Work is done strictly one phase at a time. A phase starts only when the previous phase's exit gate is met. If a gate fails, fix it inside the current phase; do not move on. Time estimates assume one developer and one GPU.

### Phase 0: Environment and Sanity Checks (half a day)

**Goal:** confirm the prototype runs and the data assumptions are right before any real compute is spent.

- Set up a Python environment from `requirements.txt` and confirm a GPU is visible to PyTorch.
- Read the MatSynth dataset card; confirm column names and whether normals are OpenGL or DirectX; update `KEYS` in `prepare_data.py` if needed.
- Write a unit test that renders a known bump map with `render()` and checks that the lit side matches the light direction.
- Check whether a lower-resolution MatSynth variant exists to cut download time.

**Deliverables:** working environment, verified data conventions, passing renderer test.

**Exit gate:** `python -m py_compile` and the renderer test pass; normal convention is documented in the README.

### Phase 1: Data Preparation (half a day)

**Goal:** a clean, cached subset of MatSynth.

- Run `prepare_data.py --n 200` first, inspect the cached files visually, then scale to 800 to 4,000 materials.
- Check the category mix; make sure bark, wood, stone, fabric and concrete are represented.
- Hold out 5% of materials for validation, split by material.
- Generate the attribution list from dataset metadata.

**Deliverables:** `data/` folder of .npz files, category count table, attribution file.

**Exit gate:** a grid of 16 random materials (all five maps) looks correct to the eye, with no blank, inverted or misaligned maps.

### Phase 2: Smoke-Test Training (half a day)

**Goal:** prove the training loop learns something before committing hours of GPU time.

- Train for 500 to 1,000 steps on a 200-material subset.
- Confirm loss decreases and no NaNs appear; check `runs/val_*.png`.
- Overfit test: train on 8 materials and confirm the model reproduces them almost exactly.
- Time a step to estimate full-run duration.

**Deliverables:** smoke-test checkpoint, validation grids, measured steps per second.

**Exit gate:** overfit test succeeds; predicted normals and base color are recognizably related to the targets.

### Phase 3: Full Training Run (1 day, mostly unattended)

**Goal:** the first real model checkpoint.

- Run `train.py --steps 15000 --bs 16` on the full cached subset.
- Monitor loss curves and validation grids every 1,000 steps; keep the best checkpoint.
- Log hyperparameters, seed, git commit and dataset size with the checkpoint.

**Deliverables:** `model.pt` (v1 candidate), training log, validation grids over time.

**Exit gate:** validation loss has plateaued or the step budget is spent, and the checkpoint is saved and loadable by `infer.py`.

### Phase 4: Evaluation and Iteration (2 to 3 days)

**Goal:** measure quality and fix the biggest failure modes.

- Write an evaluation script computing normal angular error, per-map L1 and re-render error on the validation set (targets in Section 8.6).
- Build the regression set: 50 real phone photos across 10 material categories, including tree bark.
- Review outputs by eye; list the top three failure modes (for example baked-in shadows, flat roughness, wrong normal direction).
- Apply targeted fixes: augmentations (blur, JPEG, vignetting), loss weights, more data, or longer training. Retrain as needed.

**Deliverables:** evaluation report, regression set, model v1 with a model card.

**Exit gate:** most metric targets met and at least 7 of 10 reviewers rate the real-photo results "usable"; otherwise iterate within this phase.

### Phase 5: Inference Package and CLI (1 to 2 days)

**Goal:** a reliable way to run the model outside the training code.

- Harden `infer.py`: EXIF orientation, input size limits, large-image handling, normal format flag.
- Add post-processing functions (normal strength, height contrast, roughness bias, metallic clamp) as shared code.
- Optionally export to ONNX and benchmark speed and VRAM.
- Add ZIP export with a README of engine import settings.

**Deliverables:** tested CLI, post-processing module, optional ONNX model.

**Exit gate:** a 512 px image runs in under 5 seconds on the target GPU, and the exported maps import correctly into Blender.

### Phase 6: API Service (1 week)

**Goal:** a deployable backend.

- Build the FastAPI service with the endpoints in Section 11, a single-GPU worker and a bounded queue.
- Add file validation, rate limiting, automatic deletion of results after 1 hour and a health endpoint reporting model version.
- Package as a Docker image; add load and failure tests.

**Deliverables:** running API, Docker image, API documentation.

**Exit gate:** 10 requests per minute sustained at 512 px with under 2% errors; uploaded images verified deleted on schedule.

### Phase 7: Web App Alpha (2 weeks)

**Goal:** the core upload-to-download experience.

- Scaffold React, TypeScript, Vite and Tailwind; build upload (drag-and-drop, picker, paste, camera) with client-side validation.
- Build the results screen: map gallery, three.js preview with sphere, plane, cube and cylinder, light controls.
- Add ZIP and per-map download, and the OpenGL/DirectX toggle.
- Handle processing, error and busy states.

**Deliverables:** working alpha deployed to a staging URL.

**Exit gate:** a new user can go from upload to downloaded ZIP in under one minute without help (tested with 5 people).

### Phase 8: Web App Beta and Polish (2 weeks)

**Goal:** a launch-ready product.

- Add adjustment sliders applied in real time, tiling preview, crop tool and resolution regeneration.
- Accessibility pass to WCAG 2.1 AA, responsive layout down to 360 px, dark and light themes.
- Write the privacy policy, "Best results" tips and dataset attribution page; publish the model card.
- Add basic analytics without image content and an in-app thumbs-up/down.

**Deliverables:** beta release, documentation, model card.

**Exit gate:** accessibility audit passes; no P0 bugs open; product metrics in Section 13 are instrumented.

### Phase 9: Launch and Learn (ongoing, 2 weeks to start)

**Goal:** release publicly and collect evidence for v1.1.

- Soft launch to a small group, then public release.
- Review thumbs ratings, failure cases and the most-requested missing feature.
- Decide the v1.1 priority order from data.

**Deliverables:** public release, 30-day metrics report, prioritized v1.1 backlog.

**Exit gate:** launch metrics reviewed against Section 13 targets.

### Phase 10: v1.1 Improvements (3 to 4 weeks)

- Seamless tiling via circular padding and offset blending.
- Ambient occlusion map and 16-bit height output.
- ORM channel-packed export.
- Realistic photo augmentations, shadow-removal pre-processing and optional upscaling to 1K/2K.

**Exit gate:** each feature passes the regression set without lowering existing metrics.

### Phase Summary

| Phase | Focus | Estimated time | Gate |
| --- | --- | --- | --- |
| 0 | Environment and sanity checks | 0.5 day | Conventions verified, renderer test passes |
| 1 | Data preparation | 0.5 day | Visual grid of materials looks correct |
| 2 | Smoke-test training | 0.5 day | Overfit test succeeds |
| 3 | Full training run | 1 day | Checkpoint saved and loadable |
| 4 | Evaluation and iteration | 2 to 3 days | Metrics and reviewer targets met |
| 5 | Inference package and CLI | 1 to 2 days | Under 5 s per image, imports into Blender |
| 6 | API service | 1 week | Throughput and deletion verified |
| 7 | Web app alpha | 2 weeks | Upload-to-download under 1 minute |
| 8 | Web app beta and polish | 2 weeks | Accessibility and metrics instrumented |
| 9 | Launch and learn | 2 weeks | Metrics reviewed |
| 10 | v1.1 improvements | 3 to 4 weeks | No regression on regression set |
