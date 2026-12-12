"""Checkpoint save/load helpers shared by training, evaluation and inference."""

from __future__ import annotations

import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import torch

from .model import PBRUNet


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


@dataclass
class CheckpointMeta:
    step: int = 0
    model_version: str = "pbr-unet-v1/dev"
    dataset_size: int = 0
    seed: int = 0
    git_commit: str = field(default_factory=git_commit)
    config: dict[str, Any] = field(default_factory=dict)


def save_checkpoint(
    path: Path,
    model: PBRUNet,
    optimizer: torch.optim.Optimizer | None = None,
    meta: CheckpointMeta | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = meta or CheckpointMeta()
    payload: dict[str, Any] = {
        "model": model.state_dict(),
        "meta": asdict(meta),
    }
    if optimizer is not None:
        payload["optimizer"] = optimizer.state_dict()
    if extra:
        payload.update(extra)
    torch.save(payload, path)
    return path


def load_checkpoint(path: str | Path, device: torch.device | str = "cpu") -> tuple[PBRUNet, dict[str, Any]]:
    """Load a checkpoint and return an eval-mode model plus metadata."""
    payload = torch.load(path, map_location=device, weights_only=False)
    state = payload.get("model", payload)
    model = PBRUNet(encoder_weights=None)
    missing, unexpected = model.load_state_dict(state, strict=False)
    if missing or unexpected:
        # Only the encoder is allowed to differ when a pure ResNet checkpoint
        # is passed; anything else is a real mismatch.
        raise RuntimeError(
            f"Checkpoint does not match PBRUNet (missing={len(missing)}, unexpected={len(unexpected)})"
        )
    model.eval()
    meta = payload.get("meta", {})
    return model, meta
