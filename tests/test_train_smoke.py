"""Smoke test: the training loop runs, saves a loadable checkpoint and a grid."""

from __future__ import annotations

from pathlib import Path

import pytest

from pbr.checkpoint import load_checkpoint
from pbr.train import build_parser, train


@pytest.mark.slow
def test_train_two_steps(synthetic_data: Path, tmp_path: Path) -> None:
    args = build_parser().parse_args(
        [
            "--data", str(synthetic_data),
            "--out", str(tmp_path / "run"),
            "--steps", "2",
            "--bs", "2",
            "--size", "64",
            "--encoder-weights", "none",
            "--val-every", "2",
            "--log-every", "1",
            "--device", "cpu",
        ]
    )
    ckpt = train(args)
    assert ckpt.exists()
    model, meta = load_checkpoint(ckpt, device="cpu")
    assert meta["step"] == 2
    assert meta["dataset_size"] == 4
    assert (tmp_path / "run" / "val_000002.png").exists()
