"""Image-to-PBR: single-image SVBRDF estimation and PBR map export."""

__version__ = "1.0.0"

MAP_NAMES = ("basecolor", "normal", "roughness", "metallic", "height")
MODEL_VERSION = f"pbr-unet-v1/{__version__}"

__all__ = ["MAP_NAMES", "MODEL_VERSION", "__version__"]
