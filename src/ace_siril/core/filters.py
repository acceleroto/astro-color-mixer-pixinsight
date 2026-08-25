"""Source-guided scalar filters with edge-replicated boundaries."""

from __future__ import annotations

import math
from typing import Any, cast

import numpy as np
from numpy.typing import ArrayLike
from scipy.ndimage import convolve1d
from scipy.signal import lfilter

from .arrays import Float32Map, canonical_map

EPSILON = 1.0e-6


def clamp01(value: ArrayLike | float) -> Float32Map | float:
    """Clamp a scalar or array to the normalized range."""

    if np.isscalar(value):
        return min(1.0, max(0.0, float(cast(Any, value))))
    return np.clip(np.asarray(value), 0.0, 1.0).astype(np.float32)


def smooth_step(
    edge0: ArrayLike | float, edge1: ArrayLike | float, value: ArrayLike | float
) -> Float32Map | float:
    """ACE's cubic smooth-step with a protected denominator."""

    if np.isscalar(value):
        lower_scalar = float(cast(Any, edge0))
        upper_scalar = float(cast(Any, edge1))
        x = min(
            1.0,
            max(
                0.0,
                (float(cast(Any, value)) - lower_scalar)
                / max(EPSILON, upper_scalar - lower_scalar),
            ),
        )
        return x * x * (3.0 - 2.0 * x)
    lower_array = np.asarray(edge0, dtype=np.float32)
    upper_array = np.asarray(edge1, dtype=np.float32)
    denominator = np.maximum(EPSILON, upper_array - lower_array)
    x = np.clip(
        (np.asarray(value, dtype=np.float32) - lower_array) / denominator,
        0.0,
        1.0,
    )
    return (x * x * (3.0 - 2.0 * x)).astype(np.float32)


def soft_limit_signed(value: ArrayLike | float, limit: float) -> Float32Map | float:
    """Apply the source tanh soft limit."""

    bounded_limit = max(EPSILON, float(limit))
    if np.isscalar(value):
        return bounded_limit * math.tanh(float(cast(Any, value)) / bounded_limit)
    return (bounded_limit * np.tanh(np.asarray(value) / bounded_limit)).astype(
        np.float32
    )


def soft_knee_limit_signed(
    value: ArrayLike | float, limit: float, knee_power: float = 1.0
) -> Float32Map | float:
    """Apply ACE's exponential soft knee."""

    bounded_limit = max(EPSILON, float(limit))
    power = max(0.35, float(knee_power))
    if np.isscalar(value):
        scalar = float(cast(Any, value))
        magnitude = abs(scalar)
        compressed = bounded_limit * (
            1.0 - math.exp(-((magnitude / bounded_limit) ** power))
        )
        return math.copysign(compressed, scalar)
    array = np.asarray(value)
    array_magnitude = np.abs(array)
    array_compressed = bounded_limit * (
        1.0 - np.exp(-((array_magnitude / bounded_limit) ** power))
    )
    return (np.sign(array) * array_compressed).astype(np.float32)


def soft_deadband_signed(
    value: ArrayLike | float, threshold: float
) -> Float32Map | float:
    """Suppress values inside a deadband and softly open values outside it."""

    threshold_value = max(0.0, float(threshold))
    if np.isscalar(value):
        scalar = float(cast(Any, value))
        magnitude = abs(scalar)
        if magnitude <= threshold_value:
            return 0.0
        softened = magnitude - threshold_value
        ramp = float(smooth_step(0.0, threshold_value * 3.0 + EPSILON, softened))
        return math.copysign(softened * ramp, scalar)
    array = np.asarray(value)
    array_magnitude = np.abs(array)
    array_softened = np.maximum(0.0, array_magnitude - threshold_value)
    ramp_array = np.asarray(
        smooth_step(0.0, threshold_value * 3.0 + EPSILON, array_softened),
        dtype=np.float32,
    )
    return (np.sign(array) * array_softened * ramp_array).astype(np.float32)


def _box_blur_axis(data: Float32Map, radius: int, axis: int) -> Float32Map:
    """Perform one exact edge-replicated box pass with float64 sums."""

    radius = max(1, int(round(radius)))
    width = radius * 2 + 1
    padding = [(0, 0)] * data.ndim
    padding[axis] = (radius, radius)
    padded = np.pad(data, padding, mode="edge").astype(np.float64, copy=False)
    cumulative = np.cumsum(padded, axis=axis, dtype=np.float64)
    zero_shape = list(cumulative.shape)
    zero_shape[axis] = 1
    cumulative = np.concatenate(
        [np.zeros(zero_shape, dtype=np.float64), cumulative], axis=axis
    )
    length = data.shape[axis]
    starts = np.arange(length)
    ends = starts + width
    summed = np.take(cumulative, ends, axis=axis) - np.take(
        cumulative, starts, axis=axis
    )
    return np.asarray(summed / width, dtype=np.float32)


def box_blur(data: ArrayLike, radius: int) -> Float32Map:
    """Match ``aceBoxBlurFloat`` for a two-dimensional map."""

    array = np.asarray(data, dtype=np.float32)
    if array.ndim != 2:
        raise ValueError("box_blur expects a two-dimensional map")
    return _box_blur_axis(_box_blur_axis(array, radius, 1), radius, 0)


def _recursive_pass(data: Float32Map, axis: int, alpha: float) -> Float32Map:
    moved = np.moveaxis(data, axis, -1).astype(np.float64, copy=False)
    initial = (1.0 - alpha) * moved[..., :1]
    forward, _ = lfilter(
        [alpha],
        [1.0, -(1.0 - alpha)],
        moved,
        axis=-1,
        zi=np.broadcast_to(initial, moved[..., :1].shape),
    )
    reversed_forward = np.flip(forward, axis=-1)
    reverse_initial = (1.0 - alpha) * reversed_forward[..., :1]
    backward, _ = lfilter(
        [alpha],
        [1.0, -(1.0 - alpha)],
        reversed_forward,
        axis=-1,
        zi=np.broadcast_to(reverse_initial, reversed_forward[..., :1].shape),
    )
    return np.moveaxis(np.flip(backward, axis=-1), -1, axis).astype(np.float32)


def recursive_smooth(
    data: ArrayLike,
    radius: int,
    *,
    sigma_scale: float = 0.58,
    passes: int | None = None,
) -> Float32Map:
    """Match the source's forward/reverse recursive smoothing passes."""

    array = np.asarray(data, dtype=np.float32)
    if array.ndim != 2:
        raise ValueError("recursive_smooth expects a two-dimensional map")
    bounded_radius = max(1, int(round(radius or 1)))
    sigma = max(0.45, bounded_radius * float(sigma_scale))
    alpha = min(0.92, max(0.04, 1.0 - math.exp(-1.695 / sigma)))
    pass_count = passes if passes is not None else (2 if bounded_radius <= 2 else 3)
    current = np.array(array, dtype=np.float32, copy=True)
    for _ in range(max(1, int(pass_count))):
        temp = _recursive_pass(current, 1, alpha)
        current = _recursive_pass(temp, 0, alpha)
    return current


def gaussian_kernel(sigma: float) -> Float32Map:
    """Return the normalized source Gaussian kernel."""

    bounded_sigma = max(0.35, float(sigma or 0.75))
    radius = max(1, math.ceil(bounded_sigma * 3))
    positions = np.arange(-radius, radius + 1, dtype=np.float64)
    kernel = np.exp(-(positions * positions) / (2.0 * bounded_sigma * bounded_sigma))
    kernel /= np.sum(kernel)
    return kernel.astype(np.float32)


def isotropic_gaussian_blur(data: ArrayLike, sigma: float) -> Float32Map:
    """Apply a separable, edge-replicated Gaussian blur."""

    array = np.asarray(data, dtype=np.float32)
    if array.ndim != 2:
        raise ValueError("isotropic_gaussian_blur expects a two-dimensional map")
    kernel = gaussian_kernel(sigma)
    horizontal = convolve1d(array, kernel, axis=1, mode="nearest")
    return convolve1d(horizontal, kernel, axis=0, mode="nearest").astype(np.float32)


def soft_scale_blur(data: ArrayLike, radius: int) -> Float32Map:
    return recursive_smooth(data, radius)


def clarity_dual_zone_blur(data: ArrayLike, radius: int) -> Float32Map:
    return recursive_smooth(data, radius, sigma_scale=0.58, passes=2)


def texture_scale_blur(data: ArrayLike, radius: int) -> Float32Map:
    bounded_radius = max(1, int(round(radius or 1)))
    return recursive_smooth(
        data,
        bounded_radius,
        sigma_scale=0.38,
        passes=1 if bounded_radius <= 2 else 2,
    )


def texture_isotropic_core_blur(data: ArrayLike, radius: int) -> Float32Map:
    return isotropic_gaussian_blur(data, max(0.45, float(radius) * 0.62))


def texture_hybrid_fast_blur(data: ArrayLike, sigma: float) -> Float32Map:
    bounded_sigma = max(0.35, float(sigma or 0.75))
    radius = max(1, int(round(bounded_sigma / 0.62)))
    return recursive_smooth(
        data,
        radius,
        sigma_scale=0.42,
        passes=1 if radius <= 2 else 2,
    )


def local_floor(luminance: ArrayLike, radius: int) -> Float32Map:
    """Build ACE's dark-patch floor field."""

    source = canonical_map(
        luminance,
        height=np.asarray(luminance).shape[0],
        width=np.asarray(luminance).shape[1],
    )
    broad = box_blur(source, radius)
    modest = box_blur(source, max(2, int(round(radius * 0.35))))
    return np.clip(
        np.minimum(np.minimum(broad, modest), source) - 0.008, 0.0, 1.0
    ).astype(np.float32)


__all__ = [
    "EPSILON",
    "box_blur",
    "clarity_dual_zone_blur",
    "clamp01",
    "gaussian_kernel",
    "isotropic_gaussian_blur",
    "local_floor",
    "recursive_smooth",
    "soft_deadband_signed",
    "soft_knee_limit_signed",
    "soft_limit_signed",
    "soft_scale_blur",
    "smooth_step",
    "texture_hybrid_fast_blur",
    "texture_isotropic_core_blur",
    "texture_scale_blur",
]
