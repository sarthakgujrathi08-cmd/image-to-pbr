"""Generate sample surface photos for demos and the web app.

Usage: python scripts/make_samples.py [--out samples] [--n 4]

The photos are synthetic GGX renders of procedural materials: good enough to
exercise the pipeline end to end without shipping copyrighted photographs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pbr.prepare_data import synthetic_material
from pbr.renderer import render_material, sample_lights


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("samples"))
    parser.add_argument("--n", type=int, default=4)
    parser.add_argument("--size", type=int, default=512)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    for i in range(args.n):
        m = synthetic_material(rng, args.size)
        maps = {
            "basecolor": torch.from_numpy(m["base"] / 255.0).permute(2, 0, 1).unsqueeze(0),
            "normal": torch.from_numpy(m["normal"] / 255.0).permute(2, 0, 1).unsqueeze(0),
            "roughness": torch.from_numpy(m["roughness"] / 255.0).unsqueeze(0).unsqueeze(0),
            "metallic": torch.from_numpy(m["metallic"] / 255.0).unsqueeze(0).unsqueeze(0),
            "height": torch.from_numpy(m["height"] / 255.0).unsqueeze(0).unsqueeze(0),
        }
        light = sample_lights(1, generator=torch.Generator().manual_seed(i))
        rgb = render_material(maps, light)[0].clamp(0, 1).pow(1 / 2.2).permute(1, 2, 0).numpy()
        img = (rgb * 255 + 0.5).astype(np.uint8)
        path = args.out / f"{m['category']}-{i:02d}.jpg"
        Image.fromarray(img).save(path, quality=92)
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
