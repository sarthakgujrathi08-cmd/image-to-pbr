"""Runtime settings for the API, read from environment variables."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .. import MODEL_VERSION


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    checkpoint: Path | None = None
    device: str = "auto"
    model_version: str = MODEL_VERSION
    max_upload_mb: int = 20
    min_short_side: int = 256
    max_queue: int = 8
    retention_seconds: int = 3600
    default_size: int = 512
    rate_limit_per_minute: int = 60
    cleanup_interval: float = 60.0
    workdir: Path = field(default_factory=lambda: Path(tempfile.gettempdir()) / "image-to-pbr")
    cors_origins: list[str] = field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    @classmethod
    def from_env(cls) -> "Settings":
        ckpt = os.environ.get("PBR_CHECKPOINT")
        return cls(
            checkpoint=Path(ckpt) if ckpt else None,
            device=os.environ.get("PBR_DEVICE", "auto"),
            max_upload_mb=_env_int("PBR_MAX_UPLOAD_MB", 20),
            max_queue=_env_int("PBR_MAX_QUEUE", 8),
            retention_seconds=_env_int("PBR_RETENTION_SECONDS", 3600),
            default_size=_env_int("PBR_DEFAULT_SIZE", 512),
            rate_limit_per_minute=_env_int("PBR_RATE_LIMIT", 60),
            workdir=Path(os.environ.get("PBR_WORKDIR", Path(tempfile.gettempdir()) / "image-to-pbr")),
        )
