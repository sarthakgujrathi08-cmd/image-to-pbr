"""Evaluation: normal angular error, per-map L1 and re-render error.

Usage:
    python -m pbr.evaluate --data data --ckpt runs/v1/model.pt --out runs/v1/eval.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader

from .checkpoint import load_checkpoint
from .model import PBRUNet, decode_maps
from .renderer import render_material, sample_lights
from .train import MaterialDataset, collate


def normal_angular_error(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    """Mean angular error in degrees between two encoded normal maps."""
    p = F.normalize(pred * 2 - 1, dim=1)
    t = F.normalize(target * 2 - 1, dim=1)
    cos = (p * t).sum(dim=1).clamp(-1, 1)
    return torch.rad2deg(torch.acos(cos)).mean()


@torch.no_grad()
def evaluate(
    model: PBRUNet,
    dataset: MaterialDataset,
    batch_size: int = 4,
    device: torch.device | str = "cpu",
    render_lights: int = 8,
    limit: int | None = None,
) -> dict[str, float]:
    loader = DataLoader(dataset, batch_size=batch_size, collate_fn=collate, shuffle=False)
    model.eval()
    sums: dict[str, float] = {}
    count = 0
    for i, batch in enumerate(loader):
        if limit and i * batch_size >= limit:
            break
        target = {k: v.to(device) for k, v in batch.items()}
        light = sample_lights(target["basecolor"].shape[0], device=device)
        pred = decode_maps(model(render_material(target, light)))
        metrics = {
            "normal_mae_deg": float(normal_angular_error(pred["normal"], target["normal"])),
            "basecolor_l1": float(F.l1_loss(pred["basecolor"], target["basecolor"])),
            "roughness_l1": float(F.l1_loss(pred["roughness"], target["roughness"])),
            "metallic_l1": float(F.l1_loss(pred["metallic"], target["metallic"])),
            "height_l1": float(F.l1_loss(pred["height"], target["height"])),
        }
        render_err = torch.zeros((), device=device)
        for _ in range(render_lights):
            light_r = sample_lights(target["basecolor"].shape[0], device=device)
            render_err = render_err + F.l1_loss(render_material(pred, light_r), render_material(target, light_r))
        metrics["render_l1"] = float(render_err / render_lights)
        for k, v in metrics.items():
            sums[k] = sums.get(k, 0.0) + v
        count += 1
    return {k: v / max(count, 1) for k, v in sums.items()}


TARGETS = {
    "normal_mae_deg": 15.0,
    "basecolor_l1": 0.06,
    "roughness_l1": 0.12,
    "height_l1": 0.08,
    "render_l1": 0.05,
}


def report(metrics: dict[str, float]) -> str:
    lines = [f"{'metric':<18}{'value':>10}{'target':>10}  status", "-" * 50]
    for k, v in metrics.items():
        target = TARGETS.get(k)
        if target is None:
            lines.append(f"{k:<18}{v:>10.4f}{'-':>10}")
        else:
            ok = v <= target
            lines.append(f"{k:<18}{v:>10.4f}{target:>10.2f}  {'PASS' if ok else 'miss'}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--ckpt", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("runs/eval.json"))
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--bs", type=int, default=4)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()

    device = torch.device("cuda" if args.device == "auto" and torch.cuda.is_available() else ("cpu" if args.device == "auto" else args.device))
    model, meta = load_checkpoint(args.ckpt, device=device)
    model.to(device)
    dataset = MaterialDataset(args.data, "val", args.size, augment=False)
    metrics = evaluate(model, dataset, args.bs, device, limit=args.limit)
    metrics["checkpoint"] = meta.get("model_version", "unknown")
    metrics["materials"] = len(dataset)
    print(report({k: v for k, v in metrics.items() if isinstance(v, float)}))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
