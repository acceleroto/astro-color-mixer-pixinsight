"""Star, halo, background, and artifact protection maps."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from ..models import AdvancedParameters
from .arrays import Float32Map
from .filters import (
    box_blur,
    clamp01,
    isotropic_gaussian_blur,
    local_floor,
    smooth_step,
    soft_scale_blur,
)
from .morphology import (
    dilate,
    dilate_disk,
    disk_blur,
    smooth_floor_support,
    smooth_mask_support,
)

STAR_MIN_SIGNAL = 0.018
STAR_SIGMA_FACTOR = 2.25
STAR_NEAR_SATURATION = 0.92
STAR_CORE_STRENGTH = 0.96
STAR_HALO_STRENGTH = 0.60
STAR_PROTECTION_FLOOR = 0.04


@dataclass(frozen=True)
class StarProtectionMaps:
    protection_mask: Float32Map
    allowed_weight: Float32Map
    core_mask: Float32Map
    halo_mask: Float32Map


def empty_star_protection(shape: tuple[int, int]) -> StarProtectionMaps:
    protection = np.zeros(shape, dtype=np.float32)
    allowed = np.ones(shape, dtype=np.float32)
    return StarProtectionMaps(protection, allowed, protection.copy(), protection.copy())


def build_star_protection_base(
    luminance: ArrayLike, *, fast: bool = True, radius_scale: float = 1.0
) -> tuple[Float32Map, Float32Map]:
    """Build compact core and halo masks from source luminance."""

    source = np.asarray(luminance, dtype=np.float32)
    if source.ndim != 2:
        raise ValueError("luminance must be a two-dimensional map")
    scale = max(0.2, float(radius_scale))
    compact_radius = max(1, round(1 * scale))
    signal_radius = max(compact_radius + 1, round(5 * scale))
    core_blur_radius = max(1, round(2 * scale))
    core_grow_radius = max(1, round(2 * scale))
    halo_grow_radius = max(core_grow_radius + 1, round(5 * scale))
    halo_blur_radius = max(2, round(8 * scale))
    final_blur_radius = max(1, round(2 * scale))
    blur = box_blur if fast else disk_blur
    compact = blur(source, compact_radius)
    signal = blur(source, signal_radius)
    residual = np.maximum(0.0, compact - signal)
    mean = float(np.mean(residual))
    sigma = float(np.std(residual))
    threshold = max(
        STAR_MIN_SIGNAL,
        min(0.16, mean + sigma * STAR_SIGMA_FACTOR + float(np.max(residual)) * 0.025),
    )
    compactness = np.asarray(
        smooth_step(threshold * 0.55, threshold * 1.70, residual), dtype=np.float32
    )
    peak = np.asarray(
        smooth_step(
            threshold * 0.45, threshold * 1.85, np.maximum(0.0, source - signal)
        ),
        dtype=np.float32,
    )
    brightness = np.asarray(
        smooth_step(signal + threshold * 0.22, signal + threshold * 1.55, source),
        dtype=np.float32,
    )
    contrast = np.sqrt(np.clip(compactness * np.maximum(peak, brightness), 0.0, 1.0))
    saturation = np.asarray(
        smooth_step(STAR_NEAR_SATURATION - 0.08, STAR_NEAR_SATURATION, source),
        dtype=np.float32,
    )
    core_seed = np.maximum(contrast, saturation).astype(np.float32)
    core_seed = blur(core_seed, max(1, round(scale)))
    if fast:
        core = box_blur(dilate(core_seed, core_grow_radius), core_blur_radius)
        halo = box_blur(dilate(core, halo_grow_radius), halo_blur_radius)
        halo = box_blur(halo, final_blur_radius)
    else:
        core = disk_blur(dilate_disk(core_seed, core_grow_radius), core_blur_radius)
        halo = disk_blur(dilate_disk(core, halo_grow_radius), halo_blur_radius)
        halo = disk_blur(halo, final_blur_radius)
    return np.asarray(clamp01(core), dtype=np.float32), np.asarray(
        clamp01(halo), dtype=np.float32
    )


def compose_star_protection(
    core_mask: ArrayLike,
    halo_mask: ArrayLike,
    advanced: AdvancedParameters,
    *,
    protect_stars: bool = True,
    protect_halos: bool = True,
    fast: bool = True,
) -> StarProtectionMaps:
    """Compose source core/halo masks into an allowed-weight map."""

    core = np.asarray(core_mask, dtype=np.float32)
    halo = np.asarray(halo_mask, dtype=np.float32)
    if core.shape != halo.shape or core.ndim != 2:
        raise ValueError("star masks must have the same two-dimensional shape")
    shape = (int(core.shape[0]), int(core.shape[1]))
    if not protect_stars:
        return empty_star_protection(shape)
    star_strength = STAR_CORE_STRENGTH * advanced.factor("star_protection_strength")
    halo_strength = STAR_HALO_STRENGTH * advanced.factor("halo_protection_strength")
    protection = np.maximum(
        core * star_strength,
        np.maximum(0.0, halo - core * 0.45) * halo_strength
        if protect_halos
        else core * 0,
    )
    softness = max(1, round(advanced.factor("protection_softness")))
    protection = (
        box_blur(protection, softness) if fast else disk_blur(protection, softness)
    )
    protection = np.asarray(clamp01(protection), dtype=np.float32)
    allowed = np.asarray(1.0 - protection, dtype=np.float32)
    overall = advanced.factor("overall_protection_strength")
    if overall != 1:
        allowed = np.asarray(
            1.0 - np.clip(1.0 - allowed, 0.0, 1.0) * overall,
            dtype=np.float32,
        )
    allowed = np.asarray(np.clip(allowed, STAR_PROTECTION_FLOOR, 1.0), dtype=np.float32)
    return StarProtectionMaps(protection, allowed, core, halo)


def build_star_protection(
    luminance: ArrayLike,
    advanced: AdvancedParameters,
    *,
    protect_stars: bool,
    protect_halos: bool,
    fast: bool = True,
) -> StarProtectionMaps:
    source = np.asarray(luminance, dtype=np.float32)
    if not protect_stars:
        return empty_star_protection((int(source.shape[0]), int(source.shape[1])))
    core, halo = build_star_protection_base(source, fast=fast)
    return compose_star_protection(
        core,
        halo,
        advanced,
        protect_stars=protect_stars,
        protect_halos=protect_halos,
        fast=fast,
    )


def build_background_protection(
    luminance: ArrayLike,
    structure_seed: ArrayLike,
    advanced: AdvancedParameters,
) -> tuple[Float32Map, Float32Map, Float32Map]:
    """Return local floor, confidence, and allowed background weights."""

    source = np.asarray(luminance, dtype=np.float32)
    structure = np.asarray(structure_seed, dtype=np.float32)
    if source.shape != structure.shape:
        raise ValueError("luminance and structure_seed shapes must match")
    floor = local_floor(source, 32)
    floor = smooth_floor_support(floor, source, 4)
    floor_lift = np.clip((source - floor) * 4.0, 0.0, 1.0)
    confidence = np.maximum(
        np.asarray(smooth_step(0.006, 0.055, structure), dtype=np.float32),
        np.asarray(smooth_step(0.015, 0.18, floor_lift), dtype=np.float32),
    )
    confidence = smooth_mask_support(confidence, 8)
    sky_strength = advanced.factor("sky_protection_strength")
    powered = confidence if sky_strength == 1 else confidence**sky_strength
    allowed = 0.18 + (1.0 - 0.18) * powered
    overall = advanced.factor("overall_protection_strength")
    if overall != 1:
        allowed = 1.0 - np.clip(1.0 - allowed, 0.0, 1.0) * overall
    allowed = soft_scale_blur(
        np.clip(allowed, 0.0, 1.0),
        max(1, round(5 * advanced.factor("protection_softness"))),
    )
    return floor, confidence, np.clip(allowed, 0.0, 1.0).astype(np.float32)


def build_texture_grid_guard(
    luminance: ArrayLike, texture_layer: ArrayLike, strength: float
) -> tuple[Float32Map, Float32Map]:
    """Detect unsupported checker/grid energy in a texture residual."""

    source = np.asarray(luminance, dtype=np.float32)
    texture = np.asarray(texture_layer, dtype=np.float32)
    if source.shape != texture.shape or source.ndim != 2:
        raise ValueError("grid-guard inputs must be matching two-dimensional maps")
    risk = np.zeros_like(texture)
    if min(source.shape) < 3:
        return risk, np.ones_like(risk)
    center = texture[1:-1, 1:-1]
    north, south = texture[:-2, 1:-1], texture[2:, 1:-1]
    west, east = texture[1:-1, :-2], texture[1:-1, 2:]
    north_west, north_east = texture[:-2, :-2], texture[:-2, 2:]
    south_west, south_east = texture[2:, :-2], texture[2:, 2:]
    axis_second = np.abs(west - 2 * center + east) + np.abs(north - 2 * center + south)
    diagonal_second = np.abs(north_west - 2 * center + south_east) + np.abs(
        north_east - 2 * center + south_west
    )
    neighbor_mean = (north + south + west + east) * 0.25
    sign_flip = (
        ((center > 0) & (north < 0) | (center < 0) & (north > 0)).astype(np.float32)
        + ((center > 0) & (south < 0) | (center < 0) & (south > 0)).astype(np.float32)
        + ((center > 0) & (west < 0) | (center < 0) & (west > 0)).astype(np.float32)
        + ((center > 0) & (east < 0) | (center < 0) & (east > 0)).astype(np.float32)
    )
    source_center = source[1:-1, 1:-1]
    source_axis = np.abs(
        source[1:-1, :-2] - 2 * source_center + source[1:-1, 2:]
    ) + np.abs(source[:-2, 1:-1] - 2 * source_center + source[2:, 1:-1])
    source_diagonal = np.abs(
        source[:-2, :-2] - 2 * source_center + source[2:, 2:]
    ) + np.abs(source[:-2, 2:] - 2 * source_center + source[2:, :-2])
    map_energy = axis_second + diagonal_second + np.abs(center - neighbor_mean)
    unsupported = np.asarray(
        smooth_step(
            0.012, 0.070, map_energy - source_axis * 0.85 - source_diagonal * 0.85
        ),
        dtype=np.float32,
    )
    axis_bias = np.asarray(
        smooth_step(
            0.006, 0.050, axis_second - diagonal_second * 0.80 - source_axis * 0.25
        ),
        dtype=np.float32,
    )
    checker = np.asarray(
        smooth_step(0.006, 0.040, np.abs(center - neighbor_mean)), dtype=np.float32
    ) * (sign_flip / 4.0)
    active = np.asarray(smooth_step(0.0025, 0.020, np.abs(center)), dtype=np.float32)
    risk[1:-1, 1:-1] = np.clip(
        active * np.maximum.reduce((unsupported * 0.75, axis_bias * 0.65, checker)),
        0.0,
        1.0,
    )
    risk = isotropic_gaussian_blur(risk, 0.80)
    weight = np.clip(1.0 - np.clip(strength, 0.0, 1.0) * risk, 0.22, 1.0)
    return risk.astype(np.float32), weight.astype(np.float32)


__all__ = [
    "StarProtectionMaps",
    "build_background_protection",
    "build_star_protection",
    "build_star_protection_base",
    "build_texture_grid_guard",
    "compose_star_protection",
    "empty_star_protection",
]
