"""Executable numerical validation metrics without external image packages."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class MetricReport:
    mae: float
    rmse: float
    max_abs: float
    ssim: float
    sample_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))


def compare_images(
    actual: np.ndarray, expected: np.ndarray, *, mask: np.ndarray | None = None
) -> MetricReport:
    """Return MAE, RMSE, max error, and global SSIM for matching arrays."""

    observed = np.asarray(actual, dtype=np.float64)
    reference = np.asarray(expected, dtype=np.float64)
    if observed.shape != reference.shape:
        raise ValueError(
            "metric inputs must have matching shapes, got "
            f"{observed.shape} and {reference.shape}"
        )
    if observed.size == 0:
        raise ValueError("metric inputs must not be empty")
    differences = observed - reference
    if mask is not None:
        selected = np.asarray(mask, dtype=bool)
        if selected.shape != observed.shape[:2]:
            raise ValueError("metric mask must match image height and width")
        if not np.any(selected):
            raise ValueError("metric mask must select at least one sample")
        if observed.ndim == 3:
            selected = np.broadcast_to(selected[..., None], observed.shape)
        differences = differences[selected]
        observed = observed[selected]
        reference = reference[selected]
    flat_observed = observed.reshape(-1)
    flat_reference = reference.reshape(-1)
    flat_diff = differences.reshape(-1)
    mean_observed = float(np.mean(flat_observed))
    mean_reference = float(np.mean(flat_reference))
    variance_observed = float(np.var(flat_observed))
    variance_reference = float(np.var(flat_reference))
    covariance = float(
        np.mean((flat_observed - mean_observed) * (flat_reference - mean_reference))
    )
    c1 = 0.01**2
    c2 = 0.03**2
    ssim = (
        (2 * mean_observed * mean_reference + c1)
        * (2 * covariance + c2)
        / (
            (mean_observed**2 + mean_reference**2 + c1)
            * (variance_observed + variance_reference + c2)
        )
    )
    return MetricReport(
        mae=float(np.mean(np.abs(flat_diff))),
        rmse=float(np.sqrt(np.mean(flat_diff * flat_diff))),
        max_abs=float(np.max(np.abs(flat_diff))),
        ssim=float(np.clip(ssim, -1.0, 1.0)),
        sample_count=int(flat_diff.size),
    )


def validate_output(
    image: np.ndarray, *, expected_shape: tuple[int, int, int] | None = None
) -> list[str]:
    """Return durable validation errors for a rendered RGB result."""

    array = np.asarray(image)
    errors: list[str] = []
    if expected_shape is not None and array.shape != expected_shape:
        errors.append(f"shape mismatch: expected {expected_shape}, got {array.shape}")
    if array.ndim != 3 or array.shape[-1] != 3:
        errors.append("output must have shape (height, width, 3)")
    if not np.issubdtype(array.dtype, np.number):
        errors.append(f"output dtype is not numeric: {array.dtype}")
    elif not np.isfinite(array).all():
        errors.append("output contains non-finite values")
    elif np.min(array) < 0 or np.max(array) > 1:
        errors.append("output is outside normalized range [0, 1]")
    return errors


__all__ = ["MetricReport", "compare_images", "validate_output"]
