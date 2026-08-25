"""Mask morphology used by star, halo, and protection paths."""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike
from scipy.ndimage import convolve, grey_dilation, maximum_filter

from .arrays import Float32Map
from .filters import clamp01, recursive_smooth


def _radius(value: int) -> int:
    return max(1, int(round(value)))


def _disk_footprint(radius: int) -> Float32Map:
    bounded = _radius(radius)
    coordinates = np.arange(-bounded, bounded + 1)
    yy, xx = np.meshgrid(coordinates, coordinates, indexing="ij")
    return ((xx * xx + yy * yy) <= bounded * bounded).astype(np.float32)


def dilate(data: ArrayLike, radius: int) -> Float32Map:
    """Match the source's separable square dilation."""

    source = np.asarray(data, dtype=np.float32)
    if source.ndim != 2:
        raise ValueError("dilate expects a two-dimensional map")
    bounded = _radius(radius)
    output = maximum_filter(
        source,
        size=(1, bounded * 2 + 1),
        mode="nearest",
    )
    return maximum_filter(output, size=(bounded * 2 + 1, 1), mode="nearest").astype(
        np.float32
    )


def dilate_disk(data: ArrayLike, radius: int) -> Float32Map:
    """Dilate with the source's clamped disk footprint."""

    source = np.asarray(data, dtype=np.float32)
    if source.ndim != 2:
        raise ValueError("dilate_disk expects a two-dimensional map")
    return grey_dilation(
        source,
        footprint=_disk_footprint(radius),
        mode="nearest",
    ).astype(np.float32)


def disk_blur(data: ArrayLike, radius: int) -> Float32Map:
    """Average a clamped disk neighborhood."""

    source = np.asarray(data, dtype=np.float32)
    if source.ndim != 2:
        raise ValueError("disk_blur expects a two-dimensional map")
    footprint = _disk_footprint(radius)
    normalized = footprint / np.sum(footprint)
    return convolve(source, normalized, mode="nearest").astype(np.float32)


def smooth_mask_support(data: ArrayLike, radius: int) -> Float32Map:
    return np.asarray(clamp01(recursive_smooth(data, radius)), dtype=np.float32)


def smooth_floor_support(
    floor: ArrayLike, luminance: ArrayLike, radius: int
) -> Float32Map:
    smoothed = recursive_smooth(floor, radius)
    return np.minimum(np.maximum(smoothed, 0.0), np.asarray(luminance)).astype(
        np.float32
    )


def disk_radius_for_sigma(sigma: float) -> int:
    return max(1, math.ceil(max(0.35, sigma) * 3))


__all__ = [
    "dilate",
    "dilate_disk",
    "disk_blur",
    "disk_radius_for_sigma",
    "smooth_floor_support",
    "smooth_mask_support",
]
