"""FastAPI inference service for Image-to-PBR."""

from .main import create_app

app = create_app()

__all__ = ["app", "create_app"]
