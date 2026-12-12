"""CLI inference: one photo in, five PBR maps plus a relit preview out.

Usage:
    python -m pbr.infer photo.jpg --ckpt runs/v1/model.pt --out out/ --size 512
    python -m pbr.infer photo.jpg --out out/ --directx --zip
    python -m pbr.infer --ui          # optional Gradio demo
"""

from __future__ import annotations

import argparse
import io
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps

from .checkpoint import load_checkpoint
from .model import PBRUNet, decode_maps
from .postprocess import MAP_NAMES, apply_adjustments, export_zip, save_maps
from .renderer import relight_preview


def load_image(path: str | Path, max_mb: int = 20, min_side: int = 256) -> Image.Image:
    """Load an image with EXIF orientation applied and validate it."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    if p.stat().st_size > max_mb * 1024 * 1024:
        raise ValueError(f"Image is larger than {max_mb} MB")
    img = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
    if min(img.size) < min_side:
        raise ValueError(f"Image is too small ({img.size[0]}x{img.size[1]}), short side must be >= {min_side}px")
    return img


def prepare_input(img: Image.Image, size: int) -> tuple[torch.Tensor, tuple[int, int]]:
    """Resize the short side to ``size`` (multiple of 32) and return a tensor."""
    w, h = img.size
    scale = size / min(w, h)
    nw, nh = max(32, round(w * scale)), max(32, round(h * scale))
    resized = img.resize((nw, nh), Image.LANCZOS)
    arr = np.asarray(resized, dtype=np.float32) / 255.0
    tensor = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0)
    return tensor, resized.size


@torch.no_grad()
def predict_maps(
    model: PBRUNet,
    image: Image.Image,
    size: int = 512,
    device: torch.device | str = "cpu",
) -> dict[str, np.ndarray]:
    """Run the model and return uint8 maps (basecolor, normal, roughness, metallic, height)."""
    model.eval()
    tensor, _ = prepare_input(image, size)
    tensor = tensor.to(device)
    raw = model(tensor)
    maps = decode_maps(raw)
    out: dict[str, np.ndarray] = {}
    for name in MAP_NAMES:
        m = maps[name][0].detach().cpu().clamp(0, 1)
        if m.shape[0] == 3:
            out[name] = (m.permute(1, 2, 0).numpy() * 255 + 0.5).astype(np.uint8)
        else:
            out[name] = (m[0].numpy() * 255 + 0.5).astype(np.uint8)
    return out


def make_preview(maps: dict[str, np.ndarray]) -> np.ndarray:
    """Relight the maps and gamma-encode for display (uint8 RGB)."""
    tensors = {}
    for name, arr in maps.items():
        t = torch.from_numpy(np.array(arr, dtype=np.float32) / 255.0)
        if t.ndim == 3:  # HWC -> 1CHW
            t = t.permute(2, 0, 1).unsqueeze(0)
        else:  # HW -> 11HW
            t = t.unsqueeze(0).unsqueeze(0)
        tensors[name] = t
    with torch.no_grad():
        rgb = relight_preview(tensors)
    rgb = rgb[0].clamp(0, 1).pow(1 / 2.2).permute(1, 2, 0).numpy()
    return (rgb * 255 + 0.5).astype(np.uint8)


def run(
    image_path: str | Path,
    out_dir: str | Path,
    ckpt: str | Path | None = None,
    size: int = 512,
    directx: bool = False,
    zip_export: bool = False,
    device: str = "auto",
    normal_strength_value: float = 1.0,
    height_contrast: float = 1.0,
    roughness_bias: float = 0.0,
    metallic_zero: bool = False,
) -> dict[str, Path]:
    device_obj = torch.device("cuda" if device == "auto" and torch.cuda.is_available() else ("cpu" if device == "auto" else device))
    if ckpt:
        model, meta = load_checkpoint(ckpt, device=device_obj)
        model_version = meta.get("model_version", "pbr-unet-v1/unknown")
        print(f"loaded checkpoint {ckpt} ({model_version})")
    else:
        print("WARNING: no checkpoint given, using random weights (output will be noise)")
        model = PBRUNet(encoder_weights=None).to(device_obj).eval()
        model_version = "untrained"
    model.to(device_obj)

    img = load_image(image_path)
    maps = predict_maps(model, img, size=size, device=device_obj)
    preview = make_preview(maps)
    maps = apply_adjustments(
        maps,
        normal_strength_value=normal_strength_value,
        height_contrast=height_contrast,
        roughness_bias=roughness_bias,
        metallic_zero=metallic_zero,
        directx=directx,
    )
    out_dir = Path(out_dir)
    paths = {p.stem: p for p in save_maps(maps, out_dir)}
    preview_path = out_dir / "preview_relit.png"
    Image.fromarray(preview).save(preview_path)
    paths["preview_relit"] = preview_path
    if zip_export:
        zip_path = export_zip(
            maps,
            out_dir / "material.zip",
            preview=preview,
            directx=directx,
            model_version=model_version,
        )
        paths["zip"] = zip_path
    print("wrote:", ", ".join(str(p) for p in paths.values()))
    return paths


def launch_ui(ckpt: str | None, device: str) -> None:
    try:
        import gradio as gr
    except ImportError:
        raise SystemExit("Gradio is not installed. Run: python -m pip install gradio")
    device_obj = torch.device("cuda" if device == "auto" and torch.cuda.is_available() else "cpu")
    if ckpt:
        model, _ = load_checkpoint(ckpt, device=device_obj)
    else:
        model = PBRUNet(encoder_weights=None)
    model.to(device_obj).eval()

    def infer(image: Image.Image, size: int, directx: bool):
        if image is None:
            return None, None
        maps = predict_maps(model, image.convert("RGB"), size=int(size), device=device_obj)
        preview = make_preview(maps)
        maps = apply_adjustments(maps, directx=bool(directx))
        return {k: Image.fromarray(v) for k, v in maps.items()}, Image.fromarray(preview)

    with gr.Blocks(title="Image-to-PBR (dev UI)") as demo:
        gr.Markdown("# Image-to-PBR\nPhoto -> base color, normal, roughness, metallic, height.")
        with gr.Row():
            image_in = gr.Image(type="pil", label="Photo")
            preview_out = gr.Image(label="Relit preview")
        with gr.Row():
            size_in = gr.Slider(256, 1024, value=512, step=32, label="Size")
            directx_in = gr.Checkbox(label="DirectX normals")
        maps_out = {k: gr.Image(label=k) for k in MAP_NAMES}
        btn = gr.Button("Generate", variant="primary")
        btn.click(infer, [image_in, size_in, directx_in], [maps_out, preview_out])
    demo.launch()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("image", nargs="?", help="input photo (JPG/PNG/WebP)")
    p.add_argument("--ckpt", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("out"))
    p.add_argument("--size", type=int, default=512)
    p.add_argument("--directx", action="store_true")
    p.add_argument("--zip", action="store_true", dest="zip_export")
    p.add_argument("--device", default="auto")
    p.add_argument("--normal-strength", type=float, default=1.0)
    p.add_argument("--height-contrast", type=float, default=1.0)
    p.add_argument("--roughness-bias", type=float, default=0.0)
    p.add_argument("--metallic-zero", action="store_true")
    p.add_argument("--ui", action="store_true", help="launch the Gradio dev UI")
    return p


def main() -> None:
    args = build_parser().parse_args()
    if args.ui or not args.image:
        launch_ui(str(args.ckpt) if args.ckpt else None, args.device)
        return
    run(
        args.image,
        args.out,
        ckpt=args.ckpt,
        size=args.size,
        directx=args.directx,
        zip_export=args.zip_export,
        device=args.device,
        normal_strength_value=args.normal_strength,
        height_contrast=args.height_contrast,
        roughness_bias=args.roughness_bias,
        metallic_zero=args.metallic_zero,
    )


if __name__ == "__main__":
    main()
