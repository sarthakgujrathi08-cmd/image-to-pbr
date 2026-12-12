"""Inference backends: the torch model or a dependency-free heuristic.

The heuristic backend derives plausible maps from the input photo itself, so
the API and web app are fully usable before a trained checkpoint exists.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

import numpy as np
import torch
from PIL import Image, ImageFilter

from .. import MODEL_VERSION
from ..checkpoint import load_checkpoint
from ..infer import make_preview, predict_maps
from ..model import PBRUNet
from ..postprocess import normal_strength


class Backend(Protocol):
    model_version: str

    def infer(self, image: Image.Image, size: int, directx: bool) -> dict[str, Any]: ...


class TorchBackend:
    """Runs the trained PBR U-Net."""

    def __init__(self, checkpoint: str | Path, device: str = "auto") -> None:
        self.device = torch.device(
            "cuda" if device == "auto" and torch.cuda.is_available() else ("cpu" if device == "auto" else device)
        )
        self.model, meta = load_checkpoint(checkpoint, device=self.device)
        self.model.to(self.device)
        self.model_version = meta.get("model_version", MODEL_VERSION)

    def infer(self, image: Image.Image, size: int, directx: bool) -> dict[str, Any]:
        maps = predict_maps(self.model, image, size=size, device=self.device)
        preview = make_preview(maps)
        return {"maps": maps, "preview": preview}


class HeuristicBackend:
    """Derives PBR maps from the photo with classical image processing.

    This keeps the product functional without a checkpoint: luminance becomes
    height, its gradient becomes the normal, local contrast drives roughness
    and natural surfaces are treated as dielectrics.
    """

    model_version = "heuristic-v1 (no checkpoint)"

    def infer(self, image: Image.Image, size: int, directx: bool) -> dict[str, Any]:
        img = image.convert("RGB")
        w, h = img.size
        scale = size / min(w, h)
        img = img.resize((max(32, round(w * scale)), max(32, round(h * scale))), Image.LANCZOS)
        arr = np.asarray(img, dtype=np.float32) / 255.0
        lum = arr @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)

        # Height: smoothed luminance, normalized to full range.
        height_img = Image.fromarray((lum * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=2))
        height = np.asarray(height_img, dtype=np.float32) / 255.0
        height = (height - height.min()) / max(np.ptp(height), 1e-6)

        # Normal from the height gradient.
        dx = np.zeros_like(height)
        dy = np.zeros_like(height)
        dx[:, 1:-1] = (height[:, 2:] - height[:, :-2]) * 0.5
        dy[1:-1, :] = (height[2:, :] - height[:-2, :]) * 0.5
        n = np.stack([-dx * 3.0, -dy * 3.0, np.ones_like(height)], axis=-1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True).clip(min=1e-6)
        normal = ((n * 0.5 + 0.5) * 255).astype(np.uint8)

        # Roughness: inverse local contrast (smooth areas are shinier).
        blur = np.asarray(
            Image.fromarray((lum * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=6)),
            dtype=np.float32,
        ) / 255.0
        detail = np.abs(lum - blur)
        rough = np.clip(0.85 - detail * 4.0, 0.25, 0.95)
        metallic = np.zeros_like(lum)

        # Base color: photo with the lighting gradient partially removed.
        base = np.clip(arr / (0.55 + blur[..., None]), 0, 1)
        base = (base * 0.75 + arr * 0.25)

        maps = {
            "basecolor": (base * 255).astype(np.uint8),
            "normal": normal_strength(normal, 1.0),
            "roughness": (rough * 255).astype(np.uint8),
            "metallic": (metallic * 255).astype(np.uint8),
            "height": (height * 255).astype(np.uint8),
        }
        preview = make_preview(maps)
        return {"maps": maps, "preview": preview}


def create_backend(checkpoint: str | Path | None, device: str = "auto") -> Backend:
    if checkpoint:
        return TorchBackend(checkpoint, device)
    return HeuristicBackend()
