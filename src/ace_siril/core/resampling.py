"""Source-compatible block resampling and endpoint-aligned interpolation."""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike
from scipy.ndimage import map_coordinates

from .arrays import Float32Image, Float32Map


def downsample_average(data: ArrayLike, factor: int) -> tuple[Float32Map, int]:
    """Average aligned source blocks, including partial edge blocks."""

    source = np.asarray(data, dtype=np.float32)
    if source.ndim != 2:
        raise ValueError("downsample_average expects a two-dimensional map")
    bounded_factor = max(1, int(round(factor or 1)))
    if bounded_factor == 1:
        return np.array(source, copy=True), 1
    height, width = source.shape
    y_starts = np.arange(0, height, bounded_factor)
    x_starts = np.arange(0, width, bounded_factor)
    summed_y = np.add.reduceat(source.astype(np.float64), y_starts, axis=0)
    summed = np.add.reduceat(summed_y, x_starts, axis=1)
    y_counts = np.minimum(bounded_factor, height - y_starts).astype(np.float64)
    x_counts = np.minimum(bounded_factor, width - x_starts).astype(np.float64)
    counts = y_counts[:, None] * x_counts[None, :]
    return np.asarray(summed / counts, dtype=np.float32), bounded_factor


def downsample_max(data: ArrayLike, factor: int) -> tuple[Float32Map, int]:
    """Take the maximum in aligned source blocks."""

    source = np.asarray(data, dtype=np.float32)
    if source.ndim != 2:
        raise ValueError("downsample_max expects a two-dimensional map")
    bounded_factor = max(1, int(round(factor or 1)))
    if bounded_factor == 1:
        return np.array(source, copy=True), 1
    height, width = source.shape
    y_starts = np.arange(0, height, bounded_factor)
    x_starts = np.arange(0, width, bounded_factor)
    reduced_y = np.maximum.reduceat(source, y_starts, axis=0)
    reduced = np.maximum.reduceat(reduced_y, x_starts, axis=1)
    return np.asarray(reduced, dtype=np.float32), bounded_factor


def upsample_bilinear(
    data: ArrayLike, destination_width: int, destination_height: int
) -> Float32Map:
    """Use ACE's endpoint-aligned bilinear interpolation."""

    source = np.asarray(data, dtype=np.float32)
    if source.ndim != 2:
        raise ValueError("upsample_bilinear expects a two-dimensional map")
    if destination_width < 1 or destination_height < 1:
        raise ValueError("destination dimensions must be positive")
    if source.shape == (destination_height, destination_width):
        return np.array(source, copy=True)
    y_scale = (source.shape[0] - 1) / max(1, destination_height - 1)
    x_scale = (source.shape[1] - 1) / max(1, destination_width - 1)
    y = np.arange(destination_height, dtype=np.float32) * y_scale
    x = np.arange(destination_width, dtype=np.float32) * x_scale
    yy, xx = np.meshgrid(y, x, indexing="ij")
    return map_coordinates(
        source,
        [yy, xx],
        order=1,
        mode="nearest",
        prefilter=False,
    ).astype(np.float32)


def downsample_rgb_antialias(
    rgb: Float32Image, max_edge: int
) -> tuple[Float32Image, float]:
    """Match ACE's fixed 4x4 area sampling for draft RGB previews."""

    source = np.asarray(rgb, dtype=np.float32)
    if source.ndim != 3 or source.shape[2] != 3:
        raise ValueError("downsample_rgb_antialias expects HWC RGB data")
    height, width, _ = source.shape
    longest = max(width, height)
    if longest <= max_edge:
        return np.array(source, copy=True), 1.0
    scale = float(max_edge) / longest
    target_width = max(1, round(width * scale))
    target_height = max(1, round(height * scale))
    inverse = 1.0 / scale
    samples = 4
    fractions = (np.arange(samples, dtype=np.float64) + 0.5) / samples
    target_y = np.arange(target_height, dtype=np.float64)
    target_x = np.arange(target_width, dtype=np.float64)
    source_y0 = target_y[:, None] * inverse
    source_y1 = np.minimum(height, (target_y + 1.0) * inverse)[:, None]
    source_x0 = target_x[:, None] * inverse
    source_x1 = np.minimum(width, (target_x + 1.0) * inverse)[:, None]
    sample_y = np.clip(
        np.floor(source_y0 + (source_y1 - source_y0) * fractions[None, :]),
        0,
        height - 1,
    ).astype(np.intp)
    sample_x = np.clip(
        np.floor(source_x0 + (source_x1 - source_x0) * fractions[None, :]),
        0,
        width - 1,
    ).astype(np.intp)
    sampled = source[sample_y[:, :, None, None], sample_x[None, None, :, :], :]
    output = np.mean(sampled, axis=(1, 3), dtype=np.float32)
    return np.asarray(output, dtype=np.float32), scale


def max_edge_for_pixel_budget(width: int, height: int, max_pixels: int) -> int:
    """Return ACE's conservative longest-edge budget."""

    width = max(1, int(width))
    height = max(1, int(height))
    max_pixels = max(1, int(max_pixels))
    longest = max(width, height)
    if width * height <= max_pixels:
        return longest
    return max(1, math.floor(longest * math.sqrt(max_pixels / (width * height))))


__all__ = [
    "downsample_average",
    "downsample_max",
    "downsample_rgb_antialias",
    "max_edge_for_pixel_budget",
    "upsample_bilinear",
]
