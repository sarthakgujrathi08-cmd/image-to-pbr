"""Prepare MatSynth materials into cached .npz files.

Streams the MatSynth dataset from HuggingFace, downscales each material to a
fixed size and caches base color, normal, roughness, metallic and height as
uint8 arrays. Also writes the train/val split and an attribution file.

A completely offline ``--synthetic`` path generates procedural materials so
the training pipeline can be exercised without downloading the dataset.

Usage:
    python -m pbr.prepare_data --inspect
    python -m pbr.prepare_data --n 200 --out data
    python -m pbr.prepare_data --synthetic 200 --out data
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from PIL import Image, ImageOps

MAP_KEYS = ("base", "normal", "roughness", "metallic", "height")

# MatSynth column names differ between releases; match against candidates
# (case-insensitive) and allow overrides from the command line.
KEYS: dict[str, list[str]] = {
    "base": ["Base Color", "BaseColor", "base_color", "Albedo", "Diffuse"],
    "normal": ["Normal", "normal_map", "Normal Map"],
    "roughness": ["Roughness", "roughness_map", "Roughness Map"],
    "metallic": ["Metallic", "Metalness", "metallic_map", "Metallic Map"],
    "height": ["Height", "Displacement", "height_map", "Height Map"],
    "category": ["Category", "category", "Material Category"],
    "license": ["License", "license"],
    "name": ["Name", "name", "Material", "id"],
}

DATASET_ID = "gvecchio/MatSynth"


# ---------------------------------------------------------------------------
# Image helpers
# ---------------------------------------------------------------------------

def to_pil(value: Any) -> Image.Image:
    """Convert a datasets image field (PIL, dict or ndarray) to a PIL image."""
    if isinstance(value, Image.Image):
        return value
    if isinstance(value, dict):
        if value.get("path"):
            return Image.open(value["path"])
        if value.get("bytes") is not None:
            import io

            return Image.open(io.BytesIO(value["bytes"]))
    if isinstance(value, np.ndarray):
        arr = value
        if arr.dtype != np.uint8:
            arr = (np.clip(arr, 0, 1) * 255).astype(np.uint8) if arr.max() <= 1 else arr.astype(np.uint8)
        return Image.fromarray(arr)
    raise TypeError(f"Unsupported image value: {type(value)!r}")


def resize(img: Image.Image, size: int) -> Image.Image:
    """Resize preserving aspect ratio, then center crop to a square."""
    img = img.convert("RGB")
    w, h = img.size
    scale = size / min(w, h)
    if scale != 1.0:
        img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    w, h = img.size
    left, top = (w - size) // 2, (h - size) // 2
    return img.crop((left, top, left + size, top + size))


def gray(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L"), dtype=np.uint8)


def flip_green(normal: np.ndarray) -> np.ndarray:
    out = normal.copy()
    out[..., 1] = 255 - out[..., 1]
    return out


def height_to_normal_arr(height: np.ndarray, strength: float = 1.0) -> np.ndarray:
    h = height.astype(np.float32) / 255.0
    dx = np.zeros_like(h)
    dy = np.zeros_like(h)
    dx[:, 1:-1] = (h[:, 2:] - h[:, :-2]) * 0.5
    dy[1:-1, :] = (h[2:, :] - h[:-2, :]) * 0.5
    n = np.stack([-dx * strength, -dy * strength, np.ones_like(h)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True).clip(min=1e-6)
    return ((n * 0.5 + 0.5) * 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Offline synthetic materials (for smoke tests and CI)
# ---------------------------------------------------------------------------

def _smooth_noise(rng: np.random.Generator, size: int, scale: int) -> np.ndarray:
    coarse = rng.random((max(2, size // scale), max(2, size // scale))).astype(np.float32)
    img = Image.fromarray((coarse * 255).astype(np.uint8)).resize((size, size), Image.BICUBIC)
    return np.asarray(img, dtype=np.float32) / 255.0


def synthetic_material(rng: np.random.Generator, size: int = 512) -> dict[str, np.ndarray]:
    """Generate a plausible procedural PBR material (no network needed)."""
    kind = rng.choice(["wood", "brick", "fabric", "concrete", "bark", "metal"])
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size

    if kind == "wood":
        rings = 0.5 + 0.5 * np.sin((xx * 8 + 2 * _smooth_noise(rng, size, 32)) * math.pi)
        height = rings
        base = np.stack([0.45 + 0.3 * rings, 0.26 + 0.2 * rings, 0.12 + 0.1 * rings], -1)
        rough = 0.45 + 0.2 * rings
        metal = np.zeros((size, size))
    elif kind == "brick":
        rows, cols = 8, 4
        brick = ((np.floor(yy * rows) + np.floor(xx * cols + (np.floor(yy * rows) % 2) * 0.5)) % 2)
        mortar = (np.abs(((yy * rows) % 1) - 0.5) > 0.42) | (np.abs(((xx * cols) % 1) - 0.5) > 0.42)
        height = np.where(mortar, 0.2, 0.8 + 0.1 * brick)
        base = np.stack([0.55 + 0.2 * brick, 0.25 + 0.1 * brick, 0.2 + 0.05 * brick], -1)
        base[mortar] = 0.6
        rough = np.where(mortar, 0.85, 0.6)
        metal = np.zeros((size, size))
    elif kind == "fabric":
        weave = 0.5 + 0.5 * np.sin(xx * size * 0.6) * np.sin(yy * size * 0.6)
        height = 0.5 + 0.3 * weave + 0.1 * _smooth_noise(rng, size, 8)
        base = np.stack([0.25 + 0.2 * weave, 0.3 + 0.2 * weave, 0.45 + 0.2 * weave], -1)
        rough = 0.8 + 0.1 * weave
        metal = np.zeros((size, size))
    elif kind == "concrete":
        n = _smooth_noise(rng, size, 12)
        height = 0.5 + 0.25 * n
        base = np.stack([0.55 + 0.2 * n, 0.55 + 0.2 * n, 0.53 + 0.2 * n], -1)
        rough = 0.7 + 0.15 * n
        metal = np.zeros((size, size))
    elif kind == "bark":
        ridges = 0.5 + 0.5 * np.sin(xx * 20 * math.pi + 3 * _smooth_noise(rng, size, 16))
        height = ridges
        base = np.stack([0.28 + 0.2 * ridges, 0.2 + 0.15 * ridges, 0.12 + 0.1 * ridges], -1)
        rough = 0.7 + 0.2 * ridges
        metal = np.zeros((size, size))
    else:  # brushed metal
        streaks = _smooth_noise(rng, size, 4)
        height = 0.5 + 0.1 * streaks
        base = np.stack([0.6 + 0.1 * streaks] * 3, -1)
        rough = 0.25 + 0.2 * streaks
        metal = np.ones((size, size)) * 0.9

    base = np.clip(base, 0, 1)
    height_u8 = (np.clip(height, 0, 1) * 255).astype(np.uint8)
    return {
        "base": (base * 255).astype(np.uint8),
        "normal": height_to_normal_arr(height_u8, strength=2.0),
        "roughness": (np.clip(rough, 0, 1) * 255).astype(np.uint8),
        "metallic": (np.clip(metal, 0, 1) * 255).astype(np.uint8),
        "height": height_u8,
        "category": str(kind),
        "license": "CC0",
        "name": f"synthetic-{kind}-{int(rng.integers(1_000_000))}",
    }


# ---------------------------------------------------------------------------
# MatSynth loading
# ---------------------------------------------------------------------------

def _match_key(features: Iterable[str], candidates: list[str]) -> str | None:
    lower = {f.lower(): f for f in features}
    for cand in candidates:
        if cand.lower() in lower:
            return lower[cand.lower()]
    return None


def resolve_keys(feature_names: Iterable[str], overrides: dict[str, str]) -> dict[str, str]:
    names = list(feature_names)
    resolved: dict[str, str] = {}
    for map_name, candidates in KEYS.items():
        if map_name in overrides:
            resolved[map_name] = overrides[map_name]
            continue
        found = _match_key(names, candidates)
        if found:
            resolved[map_name] = found
    missing = [k for k in MAP_KEYS if k not in resolved]
    if missing:
        raise SystemExit(
            f"Could not find columns for {missing} in MatSynth features {names}.\n"
            f"Pass overrides like --keys base='Base Color' normal=Normal"
        )
    return resolved


def inspect_dataset() -> None:
    try:
        from datasets import load_dataset
    except ImportError:
        raise SystemExit("Install the data extra first: python -m pip install datasets huggingface_hub")
    ds = load_dataset(DATASET_ID, split="train", streaming=True)
    features = list(ds.features.keys())
    print(f"{DATASET_ID} features ({len(features)}):")
    for f in features:
        print(f"  - {f}")
    print("\nResolved map columns:")
    try:
        print(json.dumps(resolve_keys(features, {}), indent=2))
    except SystemExit as exc:
        print(exc)


def load_matsynth(n: int, size: int, keys: dict[str, str], shuffle_buffer: int = 64) -> Iterable[dict[str, Any]]:
    """Stream materials from MatSynth and yield resized uint8 maps."""
    try:
        from datasets import load_dataset
    except ImportError:
        raise SystemExit("Install the data extra first: python -m pip install datasets huggingface_hub")
    ds = load_dataset(DATASET_ID, split="train", streaming=True)
    ds = ds.shuffle(seed=0, buffer_size=shuffle_buffer)
    for i, ex in enumerate(ds):
        if i >= n:
            break
        maps: dict[str, Any] = {}
        for map_name in MAP_KEYS:
            img = to_pil(ex[keys[map_name]])
            if map_name == "base":
                maps[map_name] = np.asarray(resize(img, size).convert("RGB"), dtype=np.uint8)
            elif map_name == "normal":
                maps[map_name] = np.asarray(resize(img, size).convert("RGB"), dtype=np.uint8)
            else:
                maps[map_name] = gray(resize(img, size))
        maps["category"] = str(ex.get(keys.get("category", ""), "unknown")) if "category" in keys else "unknown"
        maps["license"] = str(ex.get(keys.get("license", ""), "unknown")) if "license" in keys else "unknown"
        maps["name"] = str(ex.get(keys.get("name", ""), f"material-{i:05d}")) if "name" in keys else f"material-{i:05d}"
        yield maps


def normalize_maps(maps: dict[str, Any], normal_convention: str, flip_normal: bool) -> dict[str, np.ndarray]:
    out = {k: np.asarray(maps[k], dtype=np.uint8) for k in MAP_KEYS}
    if flip_normal or normal_convention == "directx":
        out["normal"] = flip_green(out["normal"])
    return out


# ---------------------------------------------------------------------------
# Writing the cache
# ---------------------------------------------------------------------------

def write_material(out_dir: Path, index: int, maps: dict[str, np.ndarray], meta: dict[str, Any]) -> str:
    name = f"{index:05d}"
    np.savez_compressed(out_dir / f"{name}.npz", **{k: maps[k] for k in MAP_KEYS})
    meta_path = out_dir / f"{name}.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return name


def write_attribution(out_dir: Path, entries: list[dict[str, Any]]) -> None:
    lines = [
        "# Dataset attribution",
        "",
        "Materials are derived from [MatSynth](https://huggingface.co/datasets/gvecchio/MatSynth).",
        "CC0 materials are public domain; CC-BY materials require credit.",
        "",
        "| Material | Category | License |",
        "| --- | --- | --- |",
    ]
    for e in entries:
        lines.append(f"| {e['name']} | {e.get('category', 'unknown')} | {e.get('license', 'unknown')} |")
    (out_dir / "ATTRIBUTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_split(out_dir: Path, names: list[str], val_fraction: float, seed: int) -> None:
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(names))
    val_count = max(1, int(round(len(names) * val_fraction))) if len(names) > 1 else 0
    val = sorted(names[i] for i in idx[:val_count])
    train = sorted(names[i] for i in idx[val_count:])
    (out_dir / "split.json").write_text(json.dumps({"train": train, "val": val}, indent=2), encoding="utf-8")
    print(f"split: {len(train)} train / {len(val)} val")


def write_grid(out_dir: Path, count: int = 16, size: int = 256) -> Path | None:
    """Save a grid of up to 16 cached materials, all five maps per row."""
    names = sorted(p.stem for p in out_dir.glob("*.npz"))[:count]
    if not names:
        return None
    rows = []
    for name in names:
        data = np.load(out_dir / f"{name}.npz")
        row = []
        for key in MAP_KEYS:
            arr = data[key]
            if arr.ndim == 2:
                arr = np.stack([arr] * 3, -1)
            row.append(np.asarray(Image.fromarray(arr).resize((size, size))))
        rows.append(np.concatenate(row, axis=1))
    grid = np.concatenate(rows, axis=0)
    path = out_dir / "grid.png"
    Image.fromarray(grid).save(path)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=Path("data"))
    parser.add_argument("--n", type=int, default=200, help="number of MatSynth materials")
    parser.add_argument("--synthetic", type=int, default=0, help="generate N procedural materials instead")
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--val-fraction", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--inspect", action="store_true", help="print MatSynth features and resolved columns")
    parser.add_argument("--normal-convention", choices=["auto", "opengl", "directx"], default="auto")
    parser.add_argument("--flip-normal", action="store_true", help="force green-channel flip")
    parser.add_argument("--keys", nargs="*", default=[], help="column overrides, e.g. base='Base Color'")
    parser.add_argument("--grid", action="store_true", help="write a grid preview of the cache")
    args = parser.parse_args()

    if args.inspect:
        inspect_dataset()
        return

    overrides = dict(k.split("=", 1) for k in args.keys)
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.synthetic:
        rng = np.random.default_rng(args.seed)
        source = (
            synthetic_material(rng, args.size) for _ in range(args.synthetic)
        )
    else:
        keys = resolve_keys(KEYS.keys() if False else [], overrides)  # placeholder never used
        source = None

    entries: list[dict[str, Any]] = []
    names: list[str] = []

    if args.synthetic:
        for i, maps in enumerate(source):
            norm = normalize_maps(maps, args.normal_convention, args.flip_normal)
            meta = {"name": maps["name"], "category": maps["category"], "license": maps["license"], "source": "synthetic"}
            names.append(write_material(out_dir, i, norm, meta))
            entries.append(meta)
            if (i + 1) % 50 == 0:
                print(f"wrote {i + 1}/{args.synthetic}")
    else:
        # Resolve columns from the streaming dataset features.
        from datasets import load_dataset

        ds = load_dataset(DATASET_ID, split="train", streaming=True)
        keys = resolve_keys(ds.features.keys(), overrides)
        print("resolved columns:", json.dumps(keys))
        for i, maps in enumerate(load_matsynth(args.n, args.size, keys)):
            norm = normalize_maps(maps, args.normal_convention, args.flip_normal)
            meta = {"name": maps["name"], "category": maps["category"], "license": maps["license"], "source": DATASET_ID}
            names.append(write_material(out_dir, i, norm, meta))
            entries.append(meta)
            if (i + 1) % 50 == 0:
                print(f"wrote {i + 1}/{args.n}")

    write_attribution(out_dir, entries)
    write_split(out_dir, names, args.val_fraction, args.seed)
    if args.grid:
        path = write_grid(out_dir)
        if path:
            print(f"grid: {path}")
    print(f"done: {len(names)} materials in {out_dir}")


if __name__ == "__main__":
    main()
