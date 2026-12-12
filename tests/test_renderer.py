import torch

from pbr.renderer import height_to_normal, render_material, sample_lights


def test_sample_lights_are_unit_vectors_in_upper_hemisphere():
    generator = torch.Generator().manual_seed(0)
    lights = sample_lights(64, generator=generator)

    assert lights.shape == (64, 3)
    assert torch.allclose(lights.norm(dim=1), torch.ones(64), atol=1e-5)
    assert (lights[:, 2] > 0).all()


def test_height_to_normal_points_away_from_a_rising_slope():
    height = torch.linspace(0.0, 1.0, 16).view(1, 1, 1, 16).expand(1, 1, 16, 16)
    normal = height_to_normal(height)

    assert normal.shape == (1, 3, 16, 16)
    assert torch.allclose(normal.norm(dim=1), torch.ones(1, 16, 16), atol=1e-5)
    # Height rises to the right, so the surface normal tilts left (-X).
    assert normal[:, 0].mean() < 0


def test_render_material_shapes_and_range():
    maps = {
        "basecolor": torch.rand(2, 3, 8, 8),
        "normal": torch.rand(2, 3, 8, 8),
        "roughness": torch.rand(2, 1, 8, 8),
        "metallic": torch.rand(2, 1, 8, 8),
        "height": torch.rand(2, 1, 8, 8),
    }
    light_dir = torch.tensor([[0.0, 0.0, 1.0], [0.5, 0.5, 0.7]])

    image = render_material(maps, light_dir)

    assert image.shape == (2, 3, 8, 8)
    assert torch.isfinite(image).all()
    assert image.min() >= 0.0
    assert image.max() <= 1.0
