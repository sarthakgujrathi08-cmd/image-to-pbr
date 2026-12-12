import torch

from pbr.model import PBRUNet, decode_maps


def test_decode_maps_shapes_and_ranges():
    raw = torch.randn(2, 8, 16, 16)
    maps = decode_maps(raw)

    assert set(maps) == {"basecolor", "normal", "roughness", "metallic", "height"}
    assert maps["basecolor"].shape == (2, 3, 16, 16)
    assert maps["normal"].shape == (2, 3, 16, 16)
    assert maps["roughness"].shape == (2, 1, 16, 16)
    assert maps["metallic"].shape == (2, 1, 16, 16)
    assert maps["height"].shape == (2, 1, 16, 16)

    for name in ("basecolor", "roughness", "metallic", "height"):
        value = maps[name]
        assert torch.isfinite(value).all(), name
        assert value.min() >= 0.0, name
        assert value.max() <= 1.0, name

    normal = maps["normal"]
    assert torch.isfinite(normal).all()
    assert normal.min() >= -1.0
    assert normal.max() <= 1.0
    assert (normal[:, 2] >= 0.0).all()


def test_forward_preserves_arbitrary_spatial_size():
    model = PBRUNet(encoder_weights=None).eval()
    x = torch.rand(1, 3, 65, 70)

    with torch.no_grad():
        raw = model(x)

    assert raw.shape == (1, 8, 65, 70)
