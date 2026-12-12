"""Differentiable GGX renderer used for synthetic training inputs and losses.

Cook-Torrance BRDF with a GGX normal distribution, Schlick Fresnel and the
Smith-Schlick geometry term, plus a Lambertian diffuse lobe. Everything is
plain torch so it differentiates through the predicted maps.
"""

from __future__ import annotations

import math

import torch

from .model import decode_maps

EPS = 1e-6


def normalize(v: torch.Tensor, dim: int = -1) -> torch.Tensor:
    return v / v.norm(dim=dim, keepdim=True).clamp_min(EPS)


def decode_normal(normal01: torch.Tensor) -> torch.Tensor:
    """Decode an encoded normal map in [0, 1] to unit vectors in [-1, 1]."""
    n = normal01 * 2.0 - 1.0
    return normalize(n, dim=1)


def ggx_ndf(ndh: torch.Tensor, alpha: torch.Tensor) -> torch.Tensor:
    a2 = alpha * alpha
    denom = ndh * ndh * (a2 - 1.0) + 1.0
    return a2 / (math.pi * denom * denom).clamp_min(EPS)


def smith_schlick_g1(ndv: torch.Tensor, alpha: torch.Tensor) -> torch.Tensor:
    k = alpha / 2.0
    return ndv / (ndv * (1.0 - k) + k).clamp_min(EPS)


def fresnel_schlick(vdh: torch.Tensor, f0: torch.Tensor) -> torch.Tensor:
    return f0 + (1.0 - f0) * torch.pow(1.0 - vdh, 5)


def height_to_normal(height: torch.Tensor, strength: float = 1.0) -> torch.Tensor:
    """Perturb the surface normal from a height map via finite differences.

    Args:
        height: [B, 1, H, W] height map in [0, 1].
        strength: bump strength multiplier.
    Returns:
        [B, 3, H, W] unit normal (OpenGL, +Y up).
    """
    dx = torch.zeros_like(height)
    dy = torch.zeros_like(height)
    dx[..., :, 1:-1] = (height[..., :, 2:] - height[..., :, :-2]) * 0.5
    dy[..., 1:-1, :] = (height[..., 2:, :] - height[..., :-2, :]) * 0.5
    n = torch.cat([-dx * strength, -dy * strength, torch.ones_like(height)], dim=1)
    return normalize(n, dim=1)


def perturb_normal(base_normal: torch.Tensor, height: torch.Tensor, strength: float = 0.5) -> torch.Tensor:
    """Blend a height-derived bump normal with a base normal map."""
    bump = height_to_normal(height, strength=strength)
    return normalize(base_normal + bump - torch.tensor([0.0, 0.0, 1.0], device=base_normal.device).view(1, 3, 1, 1), dim=1)


def sample_lights(
    batch: int,
    device: torch.device | str = "cpu",
    generator: torch.Generator | None = None,
    flash_fraction: float = 0.5,
) -> torch.Tensor:
    """Sample light directions (surface -> light) in upper hemisphere.

    Half the samples are flash-like (close to the camera axis), half are
    wide-angle, matching the PRD's training input synthesis.
    """
    m = torch.rand(batch, 1, device=device, generator=generator)
    flash = m < flash_fraction
    # z in [0.65, 0.99] for flash-like, [0.15, 0.65] for wide angle
    z_flash = 0.65 + 0.34 * torch.rand(batch, 1, device=device, generator=generator)
    z_wide = 0.15 + 0.5 * torch.rand(batch, 1, device=device, generator=generator)
    z = torch.where(flash, z_flash, z_wide)
    r = torch.sqrt((1.0 - z * z).clamp_min(0.0))
    phi = torch.rand(batch, 1, device=device, generator=generator) * (2 * math.pi)
    xy = torch.cat([torch.cos(phi), torch.sin(phi)], dim=1) * r
    return normalize(torch.cat([xy, z], dim=1), dim=1)


def _as_map(x: torch.Tensor, ref: torch.Tensor) -> torch.Tensor:
    """Broadcast a [B, C] vector to [B, C, H, W] like ref."""
    if x.dim() == ref.dim():
        return x
    return x[:, :, None, None].expand(-1, -1, ref.shape[-2], ref.shape[-1])


def render_material(
    maps: dict[str, torch.Tensor],
    light_dir: torch.Tensor,
    light_color: torch.Tensor | None = None,
    view_dir: torch.Tensor | None = None,
    ambient: float = 0.03,
    use_height: bool = True,
    height_strength: float = 0.35,
) -> torch.Tensor:
    """Render PBR maps under a directional light.

    Args:
        maps: dict with basecolor [B,3,H,W], normal [B,3,H,W] in [0,1]
            (OpenGL), roughness/metallic/height [B,1,H,W] in [0,1].
        light_dir: [B, 3] direction from surface toward the light.
        light_color: optional [B, 3] light color (default white).
        view_dir: optional [B, 3] view direction (default straight on +Z).
        ambient: constant ambient term.
        use_height: add a subtle bump from the height map.
    Returns:
        [B, 3, H, W] rendered linear RGB in [0, 1].
    """
    base = maps["basecolor"]
    b, _, h, w = base.shape
    device, dtype = base.device, base.dtype

    normal = decode_normal(maps["normal"])
    if use_height and "height" in maps:
        normal = perturb_normal(normal, maps["height"], strength=height_strength)

    l = normalize(light_dir.to(device=device, dtype=dtype), dim=1)
    l = _as_map(l, base)
    if view_dir is None:
        v = torch.zeros(b, 3, device=device, dtype=dtype)
        v[:, 2] = 1.0
    else:
        v = normalize(view_dir.to(device=device, dtype=dtype), dim=1)
    v = _as_map(v, base)
    if light_color is None:
        light_color = torch.ones(b, 3, device=device, dtype=dtype)
    light_color = _as_map(light_color.to(device=device, dtype=dtype), base)

    hv = normalize(l + v, dim=1)
    ndl = (normal * l).sum(dim=1, keepdim=True).clamp_min(0.0)
    ndv = (normal * v).sum(dim=1, keepdim=True).clamp_min(1e-3)
    ndh = (normal * hv).sum(dim=1, keepdim=True).clamp_min(0.0)
    vdh = (v * hv).sum(dim=1, keepdim=True).clamp_min(0.0)

    roughness = maps["roughness"].clamp(0.03, 1.0)
    metallic = maps["metallic"].clamp(0.0, 1.0)
    alpha = (roughness * roughness).clamp_min(0.002)

    f0 = 0.04 * (1.0 - metallic) + base * metallic
    fresnel = fresnel_schlick(vdh, f0)
    ndf = ggx_ndf(ndh, alpha)
    g = smith_schlick_g1(ndv, alpha) * smith_schlick_g1(ndl, alpha)
    spec = (ndf * g * fresnel) / (4.0 * ndv * ndl).clamp_min(1e-4)

    kd = (1.0 - fresnel) * (1.0 - metallic)
    diffuse = kd * base / math.pi
    color = (diffuse + spec) * light_color * ndl + ambient * base
    return color.clamp(0.0, 1.0)


def render_from_raw(
    raw: torch.Tensor,
    light_dir: torch.Tensor,
    **kwargs,
) -> torch.Tensor:
    """Decode raw network output and render it (used by the rendering loss)."""
    return render_material(decode_maps(raw), light_dir, **kwargs)


def relight_preview(
    maps: dict[str, torch.Tensor],
    light_dir: torch.Tensor | None = None,
    generator: torch.Generator | None = None,
) -> torch.Tensor:
    """Convenience relight with a default three-quarter key light."""
    b = maps["basecolor"].shape[0]
    if light_dir is None:
        light_dir = torch.tensor([0.5, 0.6, 0.62], device=maps["basecolor"].device)
        light_dir = light_dir.expand(b, 3)
        if generator is not None:
            light_dir = sample_lights(b, maps["basecolor"].device, generator)
    return render_material(maps, light_dir)
