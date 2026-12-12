"""Post-processing and export tests."""

from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np

from pbr.postprocess import (
    MAP_NAMES,
    apply_adjustments,
    export_zip,
    flip_green,
    height_adjust,
    normal_strength,
    roughness_adjust,
    save_maps,
)


def sample_maps(size: int = 32) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(0)
    return {
        "basecolor": rng.integers(0, 256, (size, size, 3), dtype=np.uint8),
        "normal": rng.integers(20, 236, (size, size, 3), dtype=np.uint8),
        "roughness": rng.integers(0, 256, (size, size), dtype=np.uint8),
        "metallic": rng.integers(0, 256, (size, size), dtype=np.uint8),
        "height": rng.integers(0, 256, (size, size), dtype=np.uint8),
    }


def test_flip_green_twice_is_identity() -> None:
    normal = sample_maps()["normal"].astype(np.float32) / 255.0
    assert np.allclose(flip_green(flip_green(normal)), normal, atol=1e-6)


def test_normal_strength_zero_is_flat() -> None:
    out = normal_strength(sample_maps()["normal"], 0.0)
    assert np.all(out[..., 0] == 128)
    assert np.all(out[..., 1] == 128)
    assert np.all(out[..., 2] == 255)


def test_normal_strength_preserves_uint8() -> None:
    out = normal_strength(sample_maps()["normal"], 1.5)
    assert out.dtype == np.uint8 and out.shape == (32, 32, 3)


def test_height_and_roughness_adjust() -> None:
    h = np.linspace(0, 255, 32 * 32, dtype=np.uint8).reshape(32, 32)
    assert height_adjust(h, 2.0, 1.0).dtype == np.uint8
    assert roughness_adjust(h, 0.2, 1.5).dtype == np.uint8


def test_apply_adjustments_keys_and_directx() -> None:
    maps = sample_maps()
    out = apply_adjustments(maps, normal_strength_value=1.2, metallic_zero=True, directx=True)
    assert set(out) == set(MAP_NAMES)
    assert np.all(out["metallic"] == 0)
    gl = apply_adjustments(maps, directx=False)
    assert not np.array_equal(gl["normal"], out["normal"])


def test_save_maps_and_zip(tmp_path: Path) -> None:
    maps = sample_maps()
    paths = save_maps(maps, tmp_path / "out")
    assert len(paths) == 5 and all(p.exists() for p in paths)
    preview = np.zeros((32, 32, 3), dtype=np.uint8)
    zip_path = export_zip(maps, tmp_path / "material.zip", preview=preview, directx=True, model_version="test")
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
    expected = {f"{n}.png" for n in MAP_NAMES} | {"preview_relit.png", "README.txt"}
    assert expected <= names
    readme = zipfile.ZipFile(zip_path).read("README.txt").decode()
    assert "DirectX" in readme
