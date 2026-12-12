"""Training loop with on-the-fly synthetic input rendering.

Inputs are synthesized at every step by rendering the cached ground-truth
maps with the differentiable GGX renderer under a random light, so the model
learns from MatSynth maps without paired photo data.

Usage:
    python -m pbr.train --data data --steps 15000 --bs 16 --out runs/v1
    python -m pbr.train --data data --steps 500 --bs 4 --size 128 --out runs/smoke
    python -m pbr.train --data data --overfit 8 --steps 300 --out runs/overfit
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from torch.utils.data import DataLoader, Dataset

from .checkpoint import CheckpointMeta, load_checkpoint, save_checkpoint
from .model import PBRUNet, decode_maps
from .renderer import render_material, sample_lights

MAP_KEYS = ("basecolor", "normal", "roughness", "metallic", "height")
NPZ_KEYS = ("base", "normal", "roughness", "metallic", "height")


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------

class MaterialDataset(Dataset):
    """Cached .npz materials with train-time crop/flip augmentation."""

    def __init__(self, root: str | Path, split: str = "train", size: int = 256, augment: bool = True) -> None:
        self.root = Path(root)
        self.size = size
        self.augment = augment
        split_file = self.root / "split.json"
        if split_file.exists():
            names = json.loads(split_file.read_text(encoding="utf-8"))[split]
        else:
            all_names = sorted(p.stem for p in self.root.glob("*.npz"))
            cut = max(1, int(len(all_names) * 0.95))
            names = all_names[:cut] if split == "train" else all_names[cut:]
        self.names = names

    def __len__(self) -> int:
        return len(self.names)

    def __getitem__(self, index: int) -> dict[str, torch.Tensor]:
        data = np.load(self.root / f"{self.names[index]}.npz")
        maps = {k: data[k] for k in NPZ_KEYS}
        h, w = maps["base"].shape[:2]

        if self.augment:
            side = min(h, w, self.size)
            top = int(np.random.randint(0, h - side + 1))
            left = int(np.random.randint(0, w - side + 1))
            maps = {k: v[top : top + side, left : left + side] for k, v in maps.items()}
            if side != self.size:
                maps = {k: np.asarray(Image.fromarray(v).resize((self.size, self.size), Image.BILINEAR)) for k, v in maps.items()}
            if np.random.rand() < 0.5:  # horizontal flip: negate normal X
                maps = {k: np.ascontiguousarray(v[:, ::-1]) for k, v in maps.items()}
                n = maps["normal"].astype(np.float32) / 255.0 * 2 - 1
                n[..., 0] *= -1
                maps["normal"] = ((n * 0.5 + 0.5) * 255).astype(np.uint8)
            if np.random.rand() < 0.5:  # vertical flip: negate normal Y
                maps = {k: np.ascontiguousarray(v[::-1]) for k, v in maps.items()}
                n = maps["normal"].astype(np.float32) / 255.0 * 2 - 1
                n[..., 1] *= -1
                maps["normal"] = ((n * 0.5 + 0.5) * 255).astype(np.uint8)
        else:
            maps = {k: np.asarray(Image.fromarray(v).resize((self.size, self.size), Image.BILINEAR)) for k, v in maps.items()}

        def rgb(v: np.ndarray) -> torch.Tensor:
            return torch.from_numpy(np.array(v, copy=True)).float().permute(2, 0, 1) / 255.0

        def gray(v: np.ndarray) -> torch.Tensor:
            return torch.from_numpy(np.array(v, copy=True)).float().unsqueeze(0) / 255.0

        return {
            "basecolor": rgb(maps["base"]),
            "normal": rgb(maps["normal"]),
            "roughness": gray(maps["roughness"]),
            "metallic": gray(maps["metallic"]),
            "height": gray(maps["height"]),
        }


def collate(batch: list[dict[str, torch.Tensor]]) -> dict[str, torch.Tensor]:
    return {k: torch.stack([b[k] for b in batch]) for k in batch[0]}


# ---------------------------------------------------------------------------
# Loss
# ---------------------------------------------------------------------------

def cosine_loss(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    p = F.normalize(pred * 2 - 1, dim=1)
    t = F.normalize(target * 2 - 1, dim=1)
    return (1 - (p * t).sum(dim=1)).mean()


def composite_loss(
    pred: dict[str, torch.Tensor],
    target: dict[str, torch.Tensor],
    generator: torch.Generator | None = None,
    render_weights: bool = True,
) -> tuple[torch.Tensor, dict[str, float]]:
    """Per-map L1 + normal cosine + rendering loss under two fresh lights."""
    parts: dict[str, torch.Tensor] = {}
    parts["base"] = F.l1_loss(pred["basecolor"], target["basecolor"])
    parts["rough"] = 0.5 * F.l1_loss(pred["roughness"], target["roughness"])
    parts["metal"] = 0.5 * F.l1_loss(pred["metallic"], target["metallic"])
    parts["height"] = F.l1_loss(pred["height"], target["height"])
    parts["normal"] = F.l1_loss(pred["normal"], target["normal"]) + 0.5 * cosine_loss(pred["normal"], target["normal"])
    if render_weights:
        device = pred["basecolor"].device
        render = torch.zeros((), device=device)
        for _ in range(2):
            light = sample_lights(pred["basecolor"].shape[0], device=device, generator=generator)
            render = render + F.l1_loss(
                render_material(pred, light),
                render_material(target, light),
            )
        parts["render"] = render
    total = sum(parts.values())
    return total, {k: float(v.detach()) for k, v in parts.items()}


# ---------------------------------------------------------------------------
# Validation grid
# ---------------------------------------------------------------------------

@torch.no_grad()
def save_grid(
    model: PBRUNet,
    dataset: MaterialDataset,
    out_path: Path,
    device: torch.device,
    count: int = 4,
    generator: torch.Generator | None = None,
) -> None:
    model.eval()
    rows = []
    for i in range(min(count, len(dataset))):
        target = {k: v.unsqueeze(0).to(device) for k, v in dataset[i].items()}
        light = sample_lights(1, device=device, generator=generator)
        input_img = render_material(target, light)
        pred = decode_maps(model(input_img))
        cells = []
        for name in ("basecolor", "normal", "roughness", "metallic", "height"):
            for maps in (pred, target):
                cell = maps[name][0].detach().cpu().clamp(0, 1)
                if cell.shape[0] == 3:
                    cells.append(cell.permute(1, 2, 0))
                else:
                    cells.append(cell.permute(1, 2, 0).expand(-1, -1, 3))
        rows.append(np.concatenate([np.asarray((c.numpy() * 255).astype(np.uint8)) for c in cells], axis=1))
    grid = np.concatenate(rows, axis=0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(grid).save(out_path)
    model.train()


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------

def resolve_device(name: str) -> torch.device:
    if name == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(name)


def train(args: argparse.Namespace) -> Path:
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = resolve_device(args.device)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    dataset = MaterialDataset(args.data, "train", args.size, augment=args.overfit == 0)
    if args.overfit:
        dataset.names = dataset.names[: args.overfit]
    if len(dataset) == 0:
        raise SystemExit(f"No materials found in {args.data}. Run pbr.prepare_data first.")
    val_dataset = MaterialDataset(args.data, "val", args.size, augment=False)
    if len(val_dataset) == 0:
        val_dataset = dataset

    loader = DataLoader(
        dataset,
        batch_size=args.bs,
        shuffle=True,
        num_workers=args.workers,
        collate_fn=collate,
        drop_last=len(dataset) > args.bs,
        pin_memory=device.type == "cuda",
    )

    model = PBRUNet(encoder_weights=args.encoder_weights).to(device)
    if args.resume:
        resumed, meta = load_checkpoint(args.resume, device=device)
        model.load_state_dict(resumed.state_dict())
        print(f"resumed weights from {args.resume} (step {meta.get('step', '?')})")
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=args.lr, total_steps=max(1, args.steps), pct_start=0.1
    )
    scaler = torch.amp.GradScaler("cuda") if args.amp and device.type == "cuda" else None

    model.train()
    step = 0
    t0 = time.time()
    running: dict[str, float] = {}
    best_val = math.inf
    while step < args.steps:
        for batch in loader:
            if step >= args.steps:
                break
            target = {k: v.to(device, non_blocking=True) for k, v in batch.items()}
            light = sample_lights(target["basecolor"].shape[0], device=device)
            input_img = render_material(target, light)
            with torch.autocast(device_type=device.type, dtype=torch.bfloat16, enabled=args.amp and device.type == "cuda"):
                raw = model(input_img)
                pred = decode_maps(raw)
                loss, parts = composite_loss(pred, target)
            optimizer.zero_grad(set_to_none=True)
            if scaler is not None:
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimizer)
                scaler.update()
            else:
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
            scheduler.step()

            step += 1
            for k, v in parts.items():
                running[k] = running.get(k, 0.0) * 0.9 + v * 0.1
            if step % args.log_every == 0:
                elapsed = time.time() - t0
                rate = step / max(elapsed, 1e-6)
                summary = " ".join(f"{k}={v:.4f}" for k, v in running.items())
                print(f"step {step}/{args.steps} loss={float(loss.detach()):.4f} {summary} ({rate:.2f} it/s)", flush=True)

            if step % args.val_every == 0 or step == args.steps:
                save_grid(model, val_dataset, out_dir / f"val_{step:06d}.png", device)
                with torch.no_grad():
                    val_batch = collate([val_dataset[i] for i in range(min(args.val_batches, len(val_dataset)))])
                    val_target = {k: v.to(device) for k, v in val_batch.items()}
                    val_light = sample_lights(val_target["basecolor"].shape[0], device=device)
                    val_pred = decode_maps(model(render_material(val_target, val_light)))
                    val_loss, val_parts = composite_loss(val_pred, val_target, render_weights=False)
                print(f"  val step {step}: loss={float(val_loss):.4f} " + " ".join(f"{k}={v:.4f}" for k, v in val_parts.items()), flush=True)
                meta = CheckpointMeta(
                    step=step,
                    model_version=f"pbr-unet-v1/{args.tag}",
                    dataset_size=len(dataset),
                    seed=args.seed,
                    config={k: v for k, v in vars(args).items() if isinstance(v, (str, int, float, bool))},
                )
                ckpt = save_checkpoint(out_dir / "model.pt", model, optimizer, meta)
                if float(val_loss) < best_val:
                    best_val = float(val_loss)
                    save_checkpoint(out_dir / "best.pt", model, optimizer, meta)
                print(f"  saved {ckpt} (best={best_val:.4f})", flush=True)

    elapsed = time.time() - t0
    print(f"done: {step} steps in {elapsed:.1f}s ({step / max(elapsed, 1e-6):.2f} it/s) on {device}")
    return out_dir / "model.pt"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, default=Path("data"))
    p.add_argument("--out", type=Path, default=Path("runs/exp"))
    p.add_argument("--steps", type=int, default=15_000)
    p.add_argument("--bs", type=int, default=16)
    p.add_argument("--size", type=int, default=256)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--weight-decay", type=float, default=1e-4)
    p.add_argument("--workers", type=int, default=0)
    p.add_argument("--device", default="auto")
    p.add_argument("--amp", action="store_true")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--tag", default="dev")
    p.add_argument("--overfit", type=int, default=0, help="train on N materials with no augmentation")
    p.add_argument("--encoder-weights", default="imagenet", choices=["imagenet", "none"])
    p.add_argument("--log-every", type=int, default=10)
    p.add_argument("--val-every", type=int, default=500)
    p.add_argument("--val-batches", type=int, default=2)
    p.add_argument("--resume", type=Path, default=None)
    return p


def main() -> None:
    args = build_parser().parse_args()
    train(args)


if __name__ == "__main__":
    main()
