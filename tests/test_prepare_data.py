"""Data preparation tests (offline synthetic path)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from pbr.prepare_data import (
    flip_green,
    height_to_normal_arr,
    resolve_keys,
    synthetic_material,
    write_grid,
)


def test_synthetic_material_shapes() -> None:
    rng = np.random.default_rng(0)
    m = synthetic_material(rng, 64)
    assert m["base"].shape == (64, 64, 3)
    assert m["normal"].shape == (64, 64, 3)
    for key in ("roughness", "metallic", "height"):
        assert m[key].shape == (64, 64)
    assert m["license"] == "CC0"


def test_height_to_normal_unit_length() -> None:
    height = np.tile(np.linspace(0, 255, 32, dtype=np.uint8), (32, 1))
    normal = height_to_normal_arr(height).astype(np.float32) / 255.0 * 2 - 1
    lengths = np.linalg.norm(normal, axis=-1)
    assert np.allclose(lengths, 1.0, atol=1e-2)


def test_flip_green_involution() -> None:
    n = np.random.default_rng(0).integers(0, 256, (8, 8, 3), dtype=np.uint8)
    assert np.array_equal(flip_green(flip_green(n)), n)


def test_resolve_keys_candidates() -> None:
    features = ["Base Color", "Normal", "Roughness", "Metallic", "Height", "Category"]
    resolved = resolve_keys(features, {})
    assert resolved["base"] == "Base Color"
    assert resolved["normal"] == "Normal"
    assert resolved["category"] == "Category"


def test_write_grid(synthetic_data: Path) -> None:
    path = write_grid(synthetic_data, count=4, size=32)
    assert path is not None and path.exists()
    img = Image.open(path)
    assert img.size == (32 * 5, 32 * 4)


def test_split_and_attribution_files(synthetic_data: Path) -> None:
    import json

    split = json.loads((synthetic_data / "split.json").read_text())
    assert len(split["train"]) == 4 and len(split["val"]) == 2
    attribution = (synthetic_data / "ATTRIBUTION.md").read_text()
    assert "CC0" in attribution and "MatSynth" in attribution
