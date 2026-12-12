"""Evaluation metric tests."""

from __future__ import annotations

import torch

from pbr.evaluate import TARGETS, normal_angular_error, report


def test_normal_angular_error_identical_is_zero() -> None:
    n = torch.rand(2, 3, 16, 16)
    n[:, 2] = 1.0
    assert normal_angular_error(n, n).item() < 0.1


def test_normal_angular_error_orthogonal_is_90() -> None:
    a = torch.full((1, 3, 8, 8), 0.5)
    b = torch.full((1, 3, 8, 8), 0.5)
    a[:, 0] = 1.0  # decoded +X
    b[:, 1] = 1.0  # decoded +Y
    err = normal_angular_error(a, b).item()
    assert 85 < err < 95


def test_report_marks_pass_and_miss() -> None:
    text = report({"normal_mae_deg": TARGETS["normal_mae_deg"] - 1, "basecolor_l1": 0.5})
    assert "PASS" in text and "miss" in text
