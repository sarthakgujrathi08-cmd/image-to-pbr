"""Model architecture and decoding tests."""

from __future__ import annotations

import pytest
import torch

from pbr.model import PBRUNet, count_parameters, decode_maps

MAP_NAMES = ("basecolor", "normal", "roughness", "metallic", "height")


@pytest.fixture(scope="module")
def model() -> PBRUNet:
    return PBRUNet(encoder_weights=None).eval()


def test_forward_shapes_and_padding(model: PBRUNet) -> None:
    # 74x90 is not a multiple of 32: exercises reflect padding + crop-back.
    with torch.no_grad():
        raw = model(torch.rand(1, 3, 74, 90))
    assert raw.shape == (1, 8, 74, 90)


def test_forward_multiple_of_32(model: PBRUNet) -> None:
    with torch.no_grad():
        raw = model(torch.rand(2, 3, 64, 96))
    assert raw.shape == (2, 8, 64, 96)


def test_decode_maps_ranges() -> None:
    raw = torch.randn(2, 8, 32, 40) * 3
    maps = decode_maps(raw)
    assert set(maps) == set(MAP_NAMES)
    for name in ("basecolor", "roughness", "metallic", "height"):
        m = maps[name]
        assert m.min() >= 0 and m.max() <= 1
    assert maps["basecolor"].shape == (2, 3, 32, 40)
    assert maps["roughness"].shape == (2, 1, 32, 40)


def test_normals_are_unit_length() -> None:
    maps = decode_maps(torch.randn(4, 8, 16, 16) * 5)
    lengths = maps["normal"].norm(dim=1)
    assert torch.allclose(lengths, torch.ones_like(lengths), atol=1e-3)
    assert (maps["normal"][:, 2] >= 0).all()  # Z reconstructed positive


def test_parameter_count(model: PBRUNet) -> None:
    # ResNet34 encoder + decoder: roughly 25M per the PRD.
    assert 20_000_000 < count_parameters(model) < 35_000_000


def test_gradients_flow(model: PBRUNet) -> None:
    raw = model(torch.rand(1, 3, 64, 64, requires_grad=True))
    decode_maps(raw)["basecolor"].mean().backward()
    assert any(p.grad is not None and p.grad.abs().sum() > 0 for p in model.parameters())
