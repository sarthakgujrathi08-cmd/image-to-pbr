"""Post-processing and export of PBR maps.

All adjustments are non-destructive numpy operations applied to float maps in
[0, 1], shared by the CLI, the API and (mirrored in TypeScript) the web app.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

MAP_NAMES = ("basecolor", "normal", "roughness", "metallic", "height")

_README_TEMPLATE = """\
PBR maps generated with Image-to-PBR v{version}
model: {model_version}
normal convention: {convention}

Files
  basecolor.png  8-bit RGB   sRGB      Base Color / Albedo
  normal.png     8-bit RGB   Linear    Tangent-space normal ({convention}, +Y {y_dir})
  roughness.png  8-bit Gray  Linear    Roughness
  metallic.png   8-bit Gray  Linear    Metallic
  height.png     8-bit Gray  Linear    Height / Displacement
  preview_relit.png         Relit preview for reference

Blender (Principled BSDF)
  basecolor -> Base Color (sRGB)
  normal    -> Normal Map node -> Normal
  roughness -> Roughness
  metallic  -> Metallic
  height    -> Displacement (Midlevel 0.5)

Unity (URP/HDRP Lit)
  basecolor -> Base Map, normal -> Normal Map (OpenGL), roughness/metallic -> mask maps

Unreal
  Use DirectX normals (green channel inverted). Pack ORM as needed.

glTF / three.js
  basecolor -> map, normal -> normalMap (OpenGL), roughness -> roughnessMap, metallic -> metalnessMap
"""


def to_float(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m)
    if m.dtype == np.uint8:
        return m.astype(np.float32) / 255.0
    return np.clip(m.astype(np.float32), 0.0, 1.0)


def to_uint8(m: np.ndarray) -> np.ndarray:
    return (np.clip(m, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


def flip_green(normal: np.ndarray) -> np.ndarray:
    """OpenGL (+Y up) <-> DirectX (-Y up)."""
    out = normal.copy()
    out[..., 1] = 1.0 - out[..., 1]
    return out


def normal_strength(normal: np.ndarray, strength: float) -> np.ndarray:
    """Scale tangent-space normal XY around flat (0.5, 0.5), renormalize Z."""
    n = to_float(normal) * 2.0 - 1.0
    n[..., :2] *= float(strength)
    x, y = n[..., 0], n[..., 1]
    z = np.sqrt(np.clip(1.0 - x * x - y * y, 1e-6, 1.0))
    n[..., 2] = z
    return to_uint8(n * 0.5 + 0.5)


def height_adjust(height: np.ndarray, contrast: float = 1.0, scale: float = 1.0) -> np.ndarray:
    h = to_float(height)
    h = np.clip((h - 0.5) * float(contrast) + 0.5, 0.0, 1.0)
    h = np.clip(h * float(scale), 0.0, 1.0)
    return to_uint8(h)


def roughness_adjust(roughness: np.ndarray, bias: float = 0.0, contrast: float = 1.0) -> np.ndarray:
    r = to_float(roughness)
    r = np.clip((r - 0.5) * float(contrast) + 0.5 + float(bias), 0.0, 1.0)
    return to_uint8(r)


def metallic_clamp(metallic: np.ndarray, clamp: bool) -> np.ndarray:
    m = to_float(metallic)
    if clamp:
        m = np.zeros_like(m)
    return to_uint8(m)


def resize_maps(maps: dict[str, np.ndarray], size: int) -> dict[str, np.ndarray]:
    """Resize all maps to ``size`` x ``size`` with Lanczos for color, nearest for data."""
    out: dict[str, np.ndarray] = {}
    for name, arr in maps.items():
        img = Image.fromarray(to_uint8(arr))
        mode = "RGB" if name in ("basecolor", "normal") else "L"
        img = img.convert(mode).resize((size, size), Image.LANCZOS)
        out[name] = np.asarray(img)
    return out


def apply_adjustments(
    maps: dict[str, np.ndarray],
    normal_strength_value: float = 1.0,
    height_contrast: float = 1.0,
    height_scale: float = 1.0,
    roughness_bias: float = 0.0,
    roughness_contrast: float = 1.0,
    metallic_zero: bool = False,
    directx: bool = False,
) -> dict[str, np.ndarray]:
    """Apply the UI sliders to a dict of uint8 maps and return uint8 maps."""
    out = {k: to_uint8(v) for k, v in maps.items()}
    if "normal" in out:
        out["normal"] = normal_strength(out["normal"], normal_strength_value)
        if directx:
            out["normal"] = to_uint8(flip_green(to_float(out["normal"])))
    if "height" in out:
        out["height"] = height_adjust(out["height"], height_contrast, height_scale)
    if "roughness" in out:
        out["roughness"] = roughness_adjust(out["roughness"], roughness_bias, roughness_contrast)
    if "metallic" in out:
        out["metallic"] = metallic_clamp(out["metallic"], metallic_zero)
    return out


def save_maps(maps: dict[str, np.ndarray], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in MAP_NAMES:
        if name not in maps:
            continue
        arr = to_uint8(maps[name])
        mode = "RGB" if name in ("basecolor", "normal") else "L"
        path = out_dir / f"{name}.png"
        Image.fromarray(arr).convert(mode).save(path)
        paths.append(path)
    return paths


def export_zip(
    maps: dict[str, np.ndarray],
    out_path: Path,
    preview: np.ndarray | None = None,
    directx: bool = False,
    model_version: str = "dev",
    version: str = "1.0.0",
) -> Path:
    """Write all maps, an optional relit preview and a README into a ZIP."""
    import zipfile

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in MAP_NAMES:
            if name not in maps:
                continue
            arr = to_uint8(maps[name])
            mode = "RGB" if name in ("basecolor", "normal") else "L"
            img = Image.fromarray(arr).convert(mode)
            tmp = out_path.parent / f".{name}.png"
            img.save(tmp)
            zf.write(tmp, arcname=f"{name}.png")
            tmp.unlink()
        if preview is not None:
            tmp = out_path.parent / ".preview_relit.png"
            Image.fromarray(to_uint8(preview)).convert("RGB").save(tmp)
            zf.write(tmp, arcname="preview_relit.png")
            tmp.unlink()
        convention = "DirectX" if directx else "OpenGL"
        readme = _README_TEMPLATE.format(
            version=version,
            model_version=model_version,
            convention=convention,
            y_dir="down (DirectX)" if directx else "up (OpenGL)",
        )
        zf.writestr("README.txt", readme)
    return out_path
