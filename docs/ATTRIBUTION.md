# Attribution

Image-to-PBR is built on the **MatSynth** material dataset. MatSynth materials are published
under **CC0** or **CC-BY** licenses. This document explains what that means for users,
contributors and redistributors of the project.

## 1. Dataset

| Item | Detail |
| --- | --- |
| Dataset | MatSynth |
| Source | `gvecchio/MatSynth` on HuggingFace |
| Content | Physically based material maps (base color, normal, roughness, metallic, height, and others) |
| Licenses | CC0 and CC-BY, recorded per material in the dataset metadata |
| Used by | `pbr/prepare_data.py` (download, downscale, cache) and `pbr/train.py` |

The materials are not photographs of people or private data; they are scanned or authored
surface materials. Their licenses still carry obligations, especially for CC-BY entries.

## 2. What CC0 and CC-BY require

### CC0 (public domain dedication)

CC0 materials are dedicated to the public domain. **No credit is legally required**, but
crediting the original author is good practice and helps the dataset ecosystem.

### CC-BY

CC-BY materials are **not** public domain. They require attribution. If you use, redistribute,
or build on them, you must:

1. Credit the original creator/author.
2. Name the license (and link to it, if practical).
3. Indicate the changes you made (for example: downscaled to 512 px, cached as `.npz`,
   rendered synthetically, used for training).

CC-BY is the reason this project generates an attribution file automatically instead of
relying on memory or manual lists.

## 3. Generated attribution file

`pbr/prepare_data.py` reads the per-material license metadata and writes a credit list to:

```
data/ATTRIBUTION.md
```

That file is generated, not hand-edited. It should list every selected material with its
creator and license so that a redistribution of the data cache or of a trained checkpoint
can carry the required credits.

Notes:

- The `data/` directory is not committed to the repository; the attribution file appears
  after data preparation runs.
- Regenerate it whenever the subset changes (different material count, different filter,
  different split).
- Do not delete or trim the generated list before publishing a dataset-derived artifact.

## 4. License text references

- **CC0 1.0 Universal:** https://creativecommons.org/publicdomain/zero/1.0/
  Legal code: https://creativecommons.org/publicdomain/zero/1.0/legalcode
- **CC BY 4.0:** https://creativecommons.org/licenses/by/4.0/
  Legal code: https://creativecommons.org/licenses/by/4.0/legalcode.en

MatSynth materials may carry different CC-BY versions. Always check the version recorded in
the per-material metadata rather than assuming 4.0; the obligations are equivalent in
practice (credit, license notice, indication of changes).

## 5. Code and other assets

- The Image-to-PBR source code is **MIT licensed**, copyright (c) 2026 Sarthak Gujrathi.
  See `LICENSE`.
- Third-party Python packages (PyTorch, torchvision, NumPy, FastAPI, etc.) keep their own
  licenses; they are dependencies, not bundled assets.
- Documentation in `docs/` is part of the repository and follows the same MIT license
  unless stated otherwise.

## 6. Attribution in the product

- The web app should link to an attribution page or to `data/ATTRIBUTION.md` (PRD Phase 8).
- A ZIP exported from the service can include a short `ATTRIBUTION.txt` when it contains
  dataset-derived content. Maps generated from a user's own photo are not MatSynth content.
- The model card (`docs/MODEL_CARD.md`) states the dataset license summary.

## 7. If you publish a model or dataset derived from this work

Include at minimum:

```
Trained on MatSynth (https://huggingface.co/datasets/gvecchio/MatSynth).
MatSynth materials are licensed CC0 or CC-BY by their original authors.
Per-material credits: see data/ATTRIBUTION.md.
Changes: materials downscaled to 512 px, cached as .npz, and rendered
synthetically for training.
```

If you cannot include the full generated list, link to it and keep it available for as long
as you distribute the derived artifact.
