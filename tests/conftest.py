"""Shared pytest fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAPS = ("base", "normal", "roughness", "metallic", "height")


@pytest.fixture(scope="session")
def synthetic_data(tmp_path_factory) -> Path:
    """A tiny cached dataset (6 materials at 64px) with split and attribution."""
    from pbr.prepare_data import synthetic_material, write_attribution, write_material, write_split

    out = tmp_path_factory.mktemp("data")
    rng = np.random.default_rng(0)
    names, entries = [], []
    for i in range(6):
        material = synthetic_material(rng, 64)
        meta = {"name": material["name"], "category": material["category"], "license": material["license"]}
        names.append(write_material(out, i, {k: material[k] for k in MAPS}, meta))
        entries.append(meta)
    write_attribution(out, entries)
    write_split(out, names, 0.34, seed=0)
    return out
