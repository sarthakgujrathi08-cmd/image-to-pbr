"""End-to-end CLI inference test with random weights."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from pbr.infer import run


def test_infer_writes_maps_preview_and_zip(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    img = (rng.random((256, 320, 3)) * 255).astype(np.uint8)
    src = tmp_path / "photo.png"
    Image.fromarray(img).save(src)

    paths = run(src, tmp_path / "out", size=64, zip_export=True, device="cpu")
    for name in ("basecolor", "normal", "roughness", "metallic", "height", "preview_relit", "zip"):
        assert name in paths and paths[name].exists(), name
    assert Image.open(paths["basecolor"]).size == (80, 64)
