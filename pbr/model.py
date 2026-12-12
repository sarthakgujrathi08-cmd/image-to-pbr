"""U-Net with a ResNet34 encoder for SVBRDF (PBR map) prediction.

The network predicts 8 raw channels which are decoded into the five PBR maps:
base color (3), normal XY (2, Z reconstructed), roughness (1), metallic (1)
and height (1). Normals are OpenGL (+Y up) internally.
"""

from __future__ import annotations

from dataclasses import dataclass

import torch
import torch.nn as nn
import torch.nn.functional as F

OUT_CHANNELS = 8


def _resnet34(weights: str | None):
    """Build a torchvision ResNet34, with optional ImageNet weights."""
    try:
        from torchvision.models import ResNet34_Weights, resnet34
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ImportError(
            "torchvision is required for the ResNet34 encoder. "
            "Install it with `pip install torchvision`."
        ) from exc
    if weights is None or weights == "none":
        return resnet34(weights=None)
    if weights != "imagenet":
        raise ValueError(f"Unknown encoder weights: {weights!r}")
    return resnet34(weights=ResNet34_Weights.IMAGENET1K_V1)


class ResNet34Encoder(nn.Module):
    """ResNet34 trunk exposing skip features at /2, /4, /8, /16 and /32."""

    def __init__(self, weights: str | None = "imagenet") -> None:
        super().__init__()
        r = _resnet34(weights)
        self.stem = nn.Sequential(r.conv1, r.bn1, r.relu)
        self.pool = r.maxpool
        self.layer1 = r.layer1
        self.layer2 = r.layer2
        self.layer3 = r.layer3
        self.layer4 = r.layer4

    def forward(self, x: torch.Tensor) -> list[torch.Tensor]:
        x = self.stem(x)  # /2, 64
        s0 = x
        x = self.pool(x)
        s1 = self.layer1(x)  # /4, 64
        s2 = self.layer2(s1)  # /8, 128
        s3 = self.layer3(s2)  # /16, 256
        s4 = self.layer4(s3)  # /32, 512
        return [s0, s1, s2, s3, s4]


class ConvBlock(nn.Module):
    """Two 3x3 convolutions with BatchNorm and ReLU."""

    def __init__(self, in_ch: int, out_ch: int) -> None:
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.block(x)


class UpBlock(nn.Module):
    """Upsample, concatenate a skip feature and refine."""

    def __init__(self, in_ch: int, skip_ch: int, out_ch: int) -> None:
        super().__init__()
        self.conv = ConvBlock(in_ch + skip_ch, out_ch)

    def forward(self, x: torch.Tensor, skip: torch.Tensor) -> torch.Tensor:
        x = F.interpolate(x, size=skip.shape[-2:], mode="bilinear", align_corners=False)
        return self.conv(torch.cat([x, skip], dim=1))


@dataclass
class PBRUNetConfig:
    encoder_weights: str | None = "imagenet"
    out_channels: int = OUT_CHANNELS


class PBRUNet(nn.Module):
    """U-Net (ResNet34 encoder) predicting 8 raw PBR channels.

    Input must be RGB in [0, 1]; any spatial size is accepted (reflect padded
    to a multiple of 32 internally and cropped back).
    """

    def __init__(self, encoder_weights: str | None = "imagenet", out_channels: int = OUT_CHANNELS) -> None:
        super().__init__()
        self.encoder = ResNet34Encoder(encoder_weights)
        self.up4 = UpBlock(512, 256, 256)
        self.up3 = UpBlock(256, 128, 128)
        self.up2 = UpBlock(128, 64, 64)
        self.up1 = UpBlock(64, 64, 64)
        self.head = nn.Sequential(
            nn.Conv2d(64 + 3, 32, 3, padding=1),
            nn.ReLU(inplace=True),
            nn.Conv2d(32, out_channels, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h, w = x.shape[-2:]
        pad_h = (32 - h % 32) % 32
        pad_w = (32 - w % 32) % 32
        if pad_h or pad_w:
            x = F.pad(x, (0, pad_w, 0, pad_h), mode="reflect")
        s0, s1, s2, s3, s4 = self.encoder(x)
        d = self.up4(s4, s3)
        d = self.up3(d, s2)
        d = self.up2(d, s1)
        d = self.up1(d, s0)
        d = F.interpolate(d, size=x.shape[-2:], mode="bilinear", align_corners=False)
        raw = self.head(torch.cat([d, x], dim=1))
        return raw[..., :h, :w]


def decode_maps(raw: torch.Tensor) -> dict[str, torch.Tensor]:
    """Decode 8 raw channels into the five PBR maps.

    base color, roughness, metallic and height go through sigmoid; normal XY
    goes through tanh with a length clamp and Z is reconstructed so the vector
    is unit length. Normals are OpenGL (+Y up).
    """
    base = torch.sigmoid(raw[:, 0:3])
    nxy = torch.tanh(raw[:, 3:5])
    # Clamp XY into the unit disk so Z is real; keeps gradients finite at the rim.
    max_abs = nxy.abs().amax(dim=1, keepdim=True).clamp_min(1e-6)
    nxy = nxy / max_abs.clamp_min(1.0) * torch.tanh(max_abs)
    nxy = nxy.clamp(-0.999, 0.999)
    nz = torch.sqrt((1.0 - (nxy**2).sum(dim=1, keepdim=True)).clamp_min(1e-6))
    normal = torch.cat([nxy, nz], dim=1)
    return {
        "basecolor": base,
        "normal": normal,
        "roughness": torch.sigmoid(raw[:, 5:6]),
        "metallic": torch.sigmoid(raw[:, 6:7]),
        "height": torch.sigmoid(raw[:, 7:8]),
    }


def encode_normals(normal: torch.Tensor) -> torch.Tensor:
    """Encode a unit normal map in [-1, 1] to the network's XY parameterization."""
    return normal[:, :2]


def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


if __name__ == "__main__":  # pragma: no cover - manual check
    import argparse

    parser = argparse.ArgumentParser(description="PBR U-Net self check")
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--weights", default="none", choices=["none", "imagenet"])
    args = parser.parse_args()
    net = PBRUNet(encoder_weights=None if args.weights == "none" else args.weights).eval()
    with torch.no_grad():
        y = net(torch.rand(2, 3, args.size, args.size))
        maps = decode_maps(y)
    print(f"parameters: {count_parameters(net):,}")
    print(f"raw: {tuple(y.shape)}")
    print({k: tuple(v.shape) for k, v in maps.items()})
