"""Renderer and light sampling tests."""

from __future__ import annotations

import torch

from pbr.renderer import (
    height_to_normal,
    normalize,
    render_material,
    sample_lights,
)


def flat_maps(b: int = 1, h: int = 32, w: int = 32) -> dict[str, torch.Tensor]:
    return {
        "basecolor": torch.full((b, 3, h, w), 0.5),
        "normal": torch.full((b, 3, h, w), 0.5),
        "roughness": torch.full((b, 1, h, w), 0.4),
        "metallic": torch.zeros(b, 1, h, w),
        "height": torch.full((b, 1, h, w), 0.5),
    }


def test_sample_lights_unit_length() -> None:
    lights = sample_lights(64, "cpu", generator=torch.Generator().manual_seed(0))
    assert lights.shape == (64, 3)
    assert torch.allclose(lights.norm(dim=1), torch.ones(64), atol=1e-5)
    assert (lights[:, 2] > 0).all()  # upper hemisphere


def test_render_range_and_shape() -> None:
    maps = flat_maps(2)
    light = normalize(torch.tensor([[0.5, 0.6, 0.62]]).expand(2, 3))
    rgb = render_material(maps, light)
    assert rgb.shape == (2, 3, 32, 32)
    assert rgb.min() >= 0 and rgb.max() <= 1


def test_bump_lit_side_matches_light_direction() -> None:
    """A bump tilted toward the light must be brighter than one tilted away."""
    h = w = 32
    normal = torch.full((1, 3, h, w), 0.5)
    # Left half tilted +X, right half tilted -X.
    normal[:, 0, :, : w // 2] = 0.5 + 0.35
    normal[:, 0, :, w // 2 :] = 0.5 - 0.35
    maps = flat_maps(1, h, w)
    maps["normal"] = normal
    light = normalize(torch.tensor([[1.0, 0.0, 0.3]]))
    rgb = render_material(maps, light, use_height=False).mean(dim=1)[0]
    left = rgb[:, : w // 2].mean()
    right = rgb[:, w // 2 :].mean()
    assert left > right, f"expected light-facing side brighter ({left} vs {right})"


def test_height_to_normal_points_uphill() -> None:
    height = torch.zeros(1, 1, 16, 16)
    height[:, :, :, 8:] = 1.0  # step up to the right
    n = height_to_normal(height)
    assert torch.allclose(n.norm(dim=1), torch.ones(1, 16, 16), atol=1e-5)
    # Slope facing +X means normal X is negative.
    assert n[0, 0, 8, 7] < 0


def test_render_is_differentiable() -> None:
    maps = flat_maps(1)
    maps["basecolor"].requires_grad_(True)
    maps["roughness"].requires_grad_(True)
    light = normalize(torch.tensor([[0.3, 0.4, 0.9]]))
    loss = render_material(maps, light).mean()
    loss.backward()
    assert maps["basecolor"].grad is not None and maps["basecolor"].grad.abs().sum() > 0
    assert maps["roughness"].grad is not None
