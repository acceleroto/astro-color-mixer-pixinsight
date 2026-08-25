"""ACE Texture layer construction and production mode routing."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from ..models import (
    TEXTURE_MODE_COMPACT_GRIDGUARD,
    TEXTURE_MODE_CURRENT,
    TEXTURE_MODE_DEFAULT,
    TEXTURE_MODE_HIGH_PRODUCT_MAP,
    TEXTURE_MODE_ISOCORE,
    TEXTURE_MODE_PRODUCT_MAP,
    TEXTURE_MODE_PRODUCT_MAP_STARS,
    TEXTURE_MODE_PRODUCT_PUNCH,
    TEXTURE_MODE_RAW_DOG,
    TEXTURE_MODE_SAFE_PRODUCT_STARS,
    TEXTURE_MODE_SIGNALFIX,
    TEXTURE_MODE_SMOOTH_DOG_LIGHT,
    TEXTURE_MODE_SMOOTH_DOG_MEDIUM,
    TEXTURE_MODE_SMOOTH_DOG_STRONG,
    AdvancedParameters,
)
from .arrays import Float32Map
from .color import EPSILON
from .filters import (
    isotropic_gaussian_blur,
    smooth_step,
    soft_limit_signed,
    texture_hybrid_fast_blur,
    texture_isotropic_core_blur,
    texture_scale_blur,
)
from .protection import build_texture_grid_guard

TEXTURE_AMOUNT = 2.15
TEXTURE_EDGE_GAIN = 2.40
TEXTURE_BANDPASS_GAIN = 1.34
TEXTURE_SCALE_MIX = 0.26
TEXTURE_BANDPASS_SOFT_LIMIT = 0.145


@dataclass(frozen=True)
class TextureLayers:
    primary: Float32Map
    artifact_safe: Float32Map
    isotropic_only: Float32Map
    compact_bright_only: Float32Map
    wide: Float32Map
    dog: Float32Map
    tensor: Float32Map
    hybrid_conservative: Float32Map
    hybrid_medium: Float32Map
    hybrid_light: Float32Map
    hybrid_high: Float32Map
    confidence: Float32Map
    acceptance: Float32Map
    star_mask: Float32Map
    grid_guard: Float32Map
    grid_guard_weight: Float32Map


def _as_map(data: ArrayLike) -> Float32Map:
    source = np.asarray(data, dtype=np.float32)
    if source.ndim != 2:
        raise ValueError("Texture operations expect two-dimensional maps")
    return source


def compact_bright_precondition(
    luminance: ArrayLike, saturation: ArrayLike
) -> tuple[Float32Map, Float32Map]:
    source = _as_map(luminance)
    sat = _as_map(saturation)
    local_smooth = isotropic_gaussian_blur(source, 0.85)
    bright = np.asarray(smooth_step(0.72, 0.98, source), dtype=np.float32)
    saturated = np.asarray(smooth_step(0.22, 0.72, sat), dtype=np.float32)
    residual = np.asarray(
        smooth_step(0.006, 0.050, np.maximum(0.0, source - local_smooth)),
        dtype=np.float32,
    )
    seed = np.maximum(bright * residual, bright * saturated * 0.55)
    mask = isotropic_gaussian_blur(seed, 1.45)
    output = source * (1.0 - 0.72 * np.clip(mask, 0.0, 1.0)) + local_smooth * (
        0.72 * np.clip(mask, 0.0, 1.0)
    )
    return output.astype(np.float32), mask.astype(np.float32)


def hybrid_source_support(
    luminance: ArrayLike, sample_scale: float, fast: bool
) -> Float32Map:
    source = _as_map(luminance)
    radius_scale = min(1.0, max(0.25, float(sample_scale)))
    blur = (
        texture_hybrid_fast_blur(source, 1.2 * radius_scale)
        if fast
        else isotropic_gaussian_blur(source, 1.2 * radius_scale)
    )
    padded = np.pad(blur, 1, mode="edge")
    gx = (padded[1:-1, 2:] - padded[1:-1, :-2]) * 0.5
    gy = (padded[2:, 1:-1] - padded[:-2, 1:-1]) * 0.5
    return np.asarray(smooth_step(0.0015, 0.018, np.hypot(gx, gy)), dtype=np.float32)


def hybrid_structure_confidence(
    luminance: ArrayLike, sample_scale: float, fast: bool
) -> Float32Map:
    source = _as_map(luminance)
    radius_scale = min(1.0, max(0.25, float(sample_scale)))
    blur = (
        texture_hybrid_fast_blur(source, 1.0 * radius_scale)
        if fast
        else isotropic_gaussian_blur(source, 1.0 * radius_scale)
    )
    padded = np.pad(blur, 1, mode="edge")
    gx = (
        padded[:-2, 2:]
        + 2 * padded[1:-1, 2:]
        + padded[2:, 2:]
        - padded[:-2, :-2]
        - 2 * padded[1:-1, :-2]
        - padded[2:, :-2]
    )
    gy = (
        padded[2:, :-2]
        + 2 * padded[2:, 1:-1]
        + padded[2:, 2:]
        - padded[:-2, :-2]
        - 2 * padded[:-2, 1:-1]
        - padded[:-2, 2:]
    )
    blur_fn = texture_hybrid_fast_blur if fast else isotropic_gaussian_blur
    jxx = blur_fn(gx * gx, 1.6 * radius_scale)
    jyy = blur_fn(gy * gy, 1.6 * radius_scale)
    jxy = blur_fn(gx * gy, 1.6 * radius_scale)
    trace = jxx + jyy
    determinant = np.maximum(0.0, jxx * jyy - jxy * jxy)
    coherence = np.sqrt(
        np.maximum(0.0, trace * trace - 4.0 * determinant)
    ) / np.maximum(trace, EPSILON)
    energy = np.asarray(smooth_step(0.00002, 0.0015, trace), dtype=np.float32)
    return np.clip(coherence * energy, 0.0, 1.0).astype(np.float32)


def hybrid_star_mask(
    luminance: ArrayLike, saturation: ArrayLike, sample_scale: float, fast: bool
) -> Float32Map:
    source = _as_map(luminance)
    sat = _as_map(saturation)
    radius_scale = min(1.0, max(0.25, float(sample_scale)))
    blur_fn = texture_hybrid_fast_blur if fast else isotropic_gaussian_blur
    smooth = blur_fn(source, 1.1 * radius_scale)
    compact = np.asarray(
        smooth_step(0.006, 0.045, np.maximum(0.0, source - smooth)), dtype=np.float32
    )
    bright = np.asarray(smooth_step(0.60, 0.97, source), dtype=np.float32)
    sat_score = np.asarray(smooth_step(0.18, 0.65, sat), dtype=np.float32)
    seed = np.maximum(compact * bright, bright * sat_score * 0.45)
    return blur_fn(seed, 1.8 * radius_scale).astype(np.float32)


def build_texture_layers(
    luminance: ArrayLike,
    saturation: ArrayLike,
    advanced: AdvancedParameters,
    *,
    sample_scale: float = 1.0,
    mode: str = TEXTURE_MODE_DEFAULT,
    fast: bool = True,
    build_star_mask: bool = True,
    selected_only: bool = False,
) -> TextureLayers:
    """Build production Texture layers needed by the selected mode.

    ``selected_only`` avoids constructing layers that the active mode cannot
    consume.  The default remains the full layer set for callers that use the
    function as a mode-routing fixture or inspect multiple modes at once.
    """

    source = _as_map(luminance)
    sat = _as_map(saturation)
    if selected_only:
        return _build_selected_texture_layers(
            source,
            sat,
            advanced,
            sample_scale=sample_scale,
            mode=mode,
            fast=fast,
            build_star_mask=build_star_mask,
        )
    radius_scale = min(1.0, max(0.25, float(sample_scale)))
    texture_radius = max(1, round(3 * advanced.factor("texture_scale") * radius_scale))
    fine_radius = max(1, round(texture_radius * 0.40))
    band_radius = max(fine_radius + max(1, round(2 * radius_scale)), texture_radius)
    fine_blur = texture_scale_blur(source, fine_radius)
    band_blur = texture_scale_blur(source, band_radius)
    raw = (source - fine_blur) * TEXTURE_EDGE_GAIN + (
        fine_blur - band_blur
    ) * TEXTURE_BANDPASS_GAIN * TEXTURE_SCALE_MIX
    primary = np.asarray(
        soft_limit_signed(raw, TEXTURE_BANDPASS_SOFT_LIMIT), dtype=np.float32
    )
    preconditioned, compact_mask = compact_bright_precondition(source, sat)
    iso_fine = texture_isotropic_core_blur(preconditioned, fine_radius)
    iso_band = texture_isotropic_core_blur(preconditioned, band_radius)
    iso_raw = (preconditioned - iso_fine) * TEXTURE_EDGE_GAIN + (
        iso_fine - iso_band
    ) * TEXTURE_BANDPASS_GAIN * TEXTURE_SCALE_MIX
    artifact_safe = np.asarray(
        soft_limit_signed(iso_raw, TEXTURE_BANDPASS_SOFT_LIMIT), dtype=np.float32
    )
    source_iso_fine = texture_isotropic_core_blur(source, fine_radius)
    source_iso_band = texture_isotropic_core_blur(source, band_radius)
    isotropic_raw = (source - source_iso_fine) * TEXTURE_EDGE_GAIN + (
        source_iso_fine - source_iso_band
    ) * TEXTURE_BANDPASS_GAIN * TEXTURE_SCALE_MIX
    isotropic_only = np.asarray(
        soft_limit_signed(isotropic_raw, TEXTURE_BANDPASS_SOFT_LIMIT), dtype=np.float32
    )
    compact_fine = texture_scale_blur(preconditioned, fine_radius)
    compact_band = texture_scale_blur(preconditioned, band_radius)
    compact_raw = (preconditioned - compact_fine) * TEXTURE_EDGE_GAIN + (
        compact_fine - compact_band
    ) * TEXTURE_BANDPASS_GAIN * TEXTURE_SCALE_MIX
    compact_only = np.asarray(
        soft_limit_signed(compact_raw, TEXTURE_BANDPASS_SOFT_LIMIT), dtype=np.float32
    )
    wide_radius = max(texture_radius, round(5 * radius_scale))
    wide_fine_radius = max(1, round(wide_radius * 0.45))
    wide_fine = texture_scale_blur(source, wide_fine_radius)
    wide_band = texture_scale_blur(source, wide_radius)
    wide_raw = (source - wide_fine) * TEXTURE_EDGE_GAIN + (
        wide_fine - wide_band
    ) * TEXTURE_BANDPASS_GAIN * TEXTURE_SCALE_MIX
    wide = np.asarray(
        soft_limit_signed(wide_raw, TEXTURE_BANDPASS_SOFT_LIMIT), dtype=np.float32
    )

    blur_fn = texture_hybrid_fast_blur if fast else isotropic_gaussian_blur
    dog_a = blur_fn(source, 0.65 * radius_scale)
    dog_b = blur_fn(source, 1.60 * radius_scale)
    dog_mid_a = blur_fn(source, 1.20 * radius_scale)
    dog_mid_b = blur_fn(source, 3.20 * radius_scale)
    confidence = hybrid_structure_confidence(source, sample_scale, fast)
    support = hybrid_source_support(source, sample_scale, fast)
    tensor_gate = np.clip((0.18 + 0.82 * confidence) * (0.35 + 0.65 * support), 0, 1)
    dog = np.asarray(
        soft_limit_signed(
            (0.72 * (dog_a - dog_b) + 0.28 * (dog_mid_a - dog_mid_b)) * 3.2,
            TEXTURE_BANDPASS_SOFT_LIMIT,
        ),
        dtype=np.float32,
    )
    tensor_a = blur_fn(source, 0.75 * radius_scale)
    tensor_b = blur_fn(source, 1.90 * radius_scale)
    tensor = (
        np.asarray(
            soft_limit_signed(
                (tensor_a - tensor_b) * tensor_gate * 3.2, TEXTURE_BANDPASS_SOFT_LIMIT
            ),
            dtype=np.float32,
        )
        * tensor_gate
    )
    hybrid_light = np.asarray(
        dog * np.clip(0.60 + 0.40 * tensor_gate, 0, 1), dtype=np.float32
    )
    hybrid_medium = np.asarray(
        dog * np.clip(0.35 + 0.65 * tensor_gate, 0, 1), dtype=np.float32
    )
    conservative_gate = np.clip(
        (0.28 + 0.72 * tensor_gate) * (0.70 + 0.30 * support), 0, 1
    )
    hybrid_conservative = (
        np.asarray(
            soft_limit_signed(dog * 0.88 + tensor * 0.12, TEXTURE_BANDPASS_SOFT_LIMIT),
            dtype=np.float32,
        )
        * conservative_gate
    )
    hybrid_high = np.asarray(
        np.asarray(
            soft_limit_signed(dog * 1.20, TEXTURE_BANDPASS_SOFT_LIMIT),
            dtype=np.float32,
        )
        * np.clip(0.45 + 0.55 * tensor_gate, 0, 1),
        dtype=np.float32,
    )
    star_mask = (
        hybrid_star_mask(source, sat, sample_scale, fast)
        if build_star_mask
        else np.zeros_like(source)
    )
    _, grid_weight = build_texture_grid_guard(source, primary, 0.64)
    return TextureLayers(
        primary=primary,
        artifact_safe=artifact_safe,
        isotropic_only=isotropic_only,
        compact_bright_only=compact_only,
        wide=wide,
        dog=dog,
        tensor=tensor,
        hybrid_conservative=hybrid_conservative,
        hybrid_medium=hybrid_medium,
        hybrid_light=hybrid_light,
        hybrid_high=hybrid_high,
        confidence=confidence,
        acceptance=tensor_gate.astype(np.float32),
        star_mask=star_mask.astype(np.float32),
        grid_guard=primary * (1.0 - grid_weight),
        grid_guard_weight=grid_weight,
    )


def _build_selected_texture_layers(
    source: Float32Map,
    sat: Float32Map,
    advanced: AdvancedParameters,
    *,
    sample_scale: float,
    mode: str,
    fast: bool,
    build_star_mask: bool,
) -> TextureLayers:
    """Build only the fields required by one render mode."""

    radius_scale = min(1.0, max(0.25, float(sample_scale)))
    texture_radius = max(1, round(3 * advanced.factor("texture_scale") * radius_scale))
    fine_radius = max(1, round(texture_radius * 0.40))
    band_radius = max(fine_radius + max(1, round(2 * radius_scale)), texture_radius)
    fine_blur = texture_scale_blur(source, fine_radius)
    band_blur = texture_scale_blur(source, band_radius)
    raw = (source - fine_blur) * TEXTURE_EDGE_GAIN + (
        fine_blur - band_blur
    ) * TEXTURE_BANDPASS_GAIN * TEXTURE_SCALE_MIX
    primary = np.asarray(
        soft_limit_signed(raw, TEXTURE_BANDPASS_SOFT_LIMIT), dtype=np.float32
    )
    zeros = np.zeros_like(source, dtype=np.float32)

    dog_modes = {
        TEXTURE_MODE_RAW_DOG,
        TEXTURE_MODE_SMOOTH_DOG_LIGHT,
        TEXTURE_MODE_SMOOTH_DOG_MEDIUM,
        TEXTURE_MODE_SMOOTH_DOG_STRONG,
    }
    hybrid_modes = {
        TEXTURE_MODE_DEFAULT,
        TEXTURE_MODE_PRODUCT_MAP,
        TEXTURE_MODE_PRODUCT_MAP_STARS,
        TEXTURE_MODE_SAFE_PRODUCT_STARS,
        TEXTURE_MODE_HIGH_PRODUCT_MAP,
        TEXTURE_MODE_PRODUCT_PUNCH,
    }
    needs_compact = mode == TEXTURE_MODE_COMPACT_GRIDGUARD
    needs_isotropic = mode == TEXTURE_MODE_ISOCORE
    needs_hybrid = mode in hybrid_modes or mode not in {
        TEXTURE_MODE_CURRENT,
        TEXTURE_MODE_SIGNALFIX,
        TEXTURE_MODE_ISOCORE,
        TEXTURE_MODE_COMPACT_GRIDGUARD,
        *dog_modes,
    }
    needs_dog = mode in dog_modes or needs_hybrid

    artifact_safe = zeros
    compact_only = zeros
    dog = zeros
    tensor = zeros
    hybrid_conservative = zeros
    hybrid_medium = zeros
    hybrid_light = zeros
    hybrid_high = zeros
    acceptance = zeros
    star_mask = zeros
    grid_guard = zeros
    grid_guard_weight = zeros

    confidence = hybrid_structure_confidence(source, sample_scale, fast)

    if needs_isotropic:
        preconditioned, _ = compact_bright_precondition(source, sat)
        iso_fine = texture_isotropic_core_blur(preconditioned, fine_radius)
        iso_band = texture_isotropic_core_blur(preconditioned, band_radius)
        iso_raw = (preconditioned - iso_fine) * TEXTURE_EDGE_GAIN + (
            iso_fine - iso_band
        ) * TEXTURE_BANDPASS_GAIN * TEXTURE_SCALE_MIX
        artifact_safe = np.asarray(
            soft_limit_signed(iso_raw, TEXTURE_BANDPASS_SOFT_LIMIT),
            dtype=np.float32,
        )

    if needs_compact:
        preconditioned, _ = compact_bright_precondition(source, sat)
        compact_fine = texture_scale_blur(preconditioned, fine_radius)
        compact_band = texture_scale_blur(preconditioned, band_radius)
        compact_raw = (preconditioned - compact_fine) * TEXTURE_EDGE_GAIN + (
            compact_fine - compact_band
        ) * TEXTURE_BANDPASS_GAIN * TEXTURE_SCALE_MIX
        compact_only = np.asarray(
            soft_limit_signed(compact_raw, TEXTURE_BANDPASS_SOFT_LIMIT),
            dtype=np.float32,
        )
        _, grid_guard_weight = build_texture_grid_guard(source, primary, 0.64)
        grid_guard = primary * (1.0 - grid_guard_weight)

    if needs_dog:
        blur_fn = texture_hybrid_fast_blur if fast else isotropic_gaussian_blur
        dog_a = blur_fn(source, 0.65 * radius_scale)
        dog_b = blur_fn(source, 1.60 * radius_scale)
        dog_mid_a = blur_fn(source, 1.20 * radius_scale)
        dog_mid_b = blur_fn(source, 3.20 * radius_scale)
        dog = np.asarray(
            soft_limit_signed(
                (0.72 * (dog_a - dog_b) + 0.28 * (dog_mid_a - dog_mid_b)) * 3.2,
                TEXTURE_BANDPASS_SOFT_LIMIT,
            ),
            dtype=np.float32,
        )
        if needs_hybrid:
            support = hybrid_source_support(source, sample_scale, fast)
            tensor_gate = np.clip(
                (0.18 + 0.82 * confidence) * (0.35 + 0.65 * support), 0, 1
            )
            tensor_a = blur_fn(source, 0.75 * radius_scale)
            tensor_b = blur_fn(source, 1.90 * radius_scale)
            tensor = (
                np.asarray(
                    soft_limit_signed(
                        (tensor_a - tensor_b) * tensor_gate * 3.2,
                        TEXTURE_BANDPASS_SOFT_LIMIT,
                    ),
                    dtype=np.float32,
                )
                * tensor_gate
            )
            hybrid_light = np.asarray(
                dog * np.clip(0.60 + 0.40 * tensor_gate, 0, 1), dtype=np.float32
            )
            if mode in {
                TEXTURE_MODE_PRODUCT_MAP,
                TEXTURE_MODE_PRODUCT_MAP_STARS,
                TEXTURE_MODE_SAFE_PRODUCT_STARS,
                TEXTURE_MODE_HIGH_PRODUCT_MAP,
            }:
                hybrid_medium = np.asarray(
                    dog * np.clip(0.35 + 0.65 * tensor_gate, 0, 1),
                    dtype=np.float32,
                )
                hybrid_high = np.asarray(
                    np.asarray(
                        soft_limit_signed(dog * 1.20, TEXTURE_BANDPASS_SOFT_LIMIT),
                        dtype=np.float32,
                    )
                    * np.clip(0.45 + 0.55 * tensor_gate, 0, 1),
                    dtype=np.float32,
                )
            if mode in {
                TEXTURE_MODE_PRODUCT_MAP_STARS,
                TEXTURE_MODE_SAFE_PRODUCT_STARS,
            }:
                star_mask = (
                    hybrid_star_mask(source, sat, sample_scale, fast)
                    if build_star_mask
                    else zeros
                )
            if mode == TEXTURE_MODE_DEFAULT:
                acceptance = tensor_gate.astype(np.float32)

    return TextureLayers(
        primary=primary,
        artifact_safe=artifact_safe,
        isotropic_only=zeros,
        compact_bright_only=compact_only,
        wide=zeros,
        dog=dog,
        tensor=tensor,
        hybrid_conservative=hybrid_conservative,
        hybrid_medium=hybrid_medium,
        hybrid_light=hybrid_light,
        hybrid_high=hybrid_high,
        confidence=confidence,
        acceptance=acceptance,
        star_mask=star_mask,
        grid_guard=grid_guard,
        grid_guard_weight=grid_guard_weight,
    )


def texture_strength_multiplier(mode: str) -> float:
    multipliers = {
        TEXTURE_MODE_ISOCORE: 1.50,
        TEXTURE_MODE_COMPACT_GRIDGUARD: 1.50,
        TEXTURE_MODE_SIGNALFIX: 1.50,
    }
    return multipliers.get(mode, 1.0)


def texture_product_mix(
    value: float, *, safe: bool = False, high_only: bool = False
) -> tuple[float, float, float]:
    magnitude = min(150.0, abs(float(value)))
    if high_only:
        high = float(smooth_step(50, 150, magnitude))
        return 0.0, 1.0 - high, high
    if safe:
        transition = float(smooth_step(40, 125, magnitude))
        return 1.0 - transition, transition, 0.0
    if magnitude <= 100:
        transition = float(smooth_step(20, 100, magnitude))
        return 1.0 - transition, transition, 0.0
    transition = float(smooth_step(100, 150, magnitude))
    return 0.0, 1.0 - transition, transition


def texture_layer_for_mode(
    layers: TextureLayers, mode: str, value: float
) -> Float32Map:
    if mode == TEXTURE_MODE_CURRENT:
        return layers.primary
    if mode == TEXTURE_MODE_ISOCORE:
        return layers.artifact_safe
    if mode == TEXTURE_MODE_COMPACT_GRIDGUARD:
        return layers.compact_bright_only * layers.grid_guard_weight
    if mode == TEXTURE_MODE_SIGNALFIX:
        aa = isotropic_gaussian_blur(layers.primary, 0.48)
        return (0.55 * aa + 0.45 * layers.primary).astype(np.float32)
    if mode == TEXTURE_MODE_RAW_DOG:
        return layers.dog
    if mode == TEXTURE_MODE_SMOOTH_DOG_LIGHT:
        return isotropic_gaussian_blur(layers.dog, 0.60)
    if mode == TEXTURE_MODE_SMOOTH_DOG_MEDIUM:
        return isotropic_gaussian_blur(layers.dog, 0.90)
    if mode == TEXTURE_MODE_SMOOTH_DOG_STRONG:
        return isotropic_gaussian_blur(layers.dog, 1.30)
    if mode == TEXTURE_MODE_PRODUCT_PUNCH:
        magnitude = min(100.0, abs(float(value)))
        low_punch = 1.0 - float(smooth_step(34, 82, magnitude))
        dark_ramp = float(smooth_step(28, 90, magnitude))
        layer = layers.hybrid_light + layers.primary * (
            np.where(
                layers.primary >= 0, 0.18 + 0.18 * low_punch, 0.045 + 0.065 * dark_ramp
            )
        )
        return np.asarray(
            soft_limit_signed(layer, TEXTURE_BANDPASS_SOFT_LIMIT), dtype=np.float32
        )
    if mode in {
        TEXTURE_MODE_PRODUCT_MAP,
        TEXTURE_MODE_PRODUCT_MAP_STARS,
        TEXTURE_MODE_SAFE_PRODUCT_STARS,
        TEXTURE_MODE_HIGH_PRODUCT_MAP,
    }:
        medium, light, high = texture_product_mix(
            value,
            safe=mode == TEXTURE_MODE_SAFE_PRODUCT_STARS,
            high_only=mode == TEXTURE_MODE_HIGH_PRODUCT_MAP,
        )
        layer = (
            layers.hybrid_medium * medium
            + layers.hybrid_light * light
            + layers.hybrid_high * high
        )
        if mode in {TEXTURE_MODE_PRODUCT_MAP_STARS, TEXTURE_MODE_SAFE_PRODUCT_STARS}:
            hygiene = (0.22 if mode == TEXTURE_MODE_SAFE_PRODUCT_STARS else 0.16) + (
                0.28 if mode == TEXTURE_MODE_SAFE_PRODUCT_STARS else 0.24
            ) * float(smooth_step(25, 150, abs(float(value))))
            layer *= 1.0 - hygiene * np.clip(layers.star_mask, 0, 1)
        return layer.astype(np.float32)
    return layers.hybrid_light


def texture_coherent_open(confidence: ArrayLike) -> Float32Map:
    value = np.clip(np.asarray(confidence, dtype=np.float32), 0.0, 1.0)
    return (0.20 + 0.80 * value * value).astype(np.float32)


__all__ = [
    "TEXTURE_AMOUNT",
    "TEXTURE_BANDPASS_SOFT_LIMIT",
    "TextureLayers",
    "build_texture_layers",
    "compact_bright_precondition",
    "hybrid_source_support",
    "hybrid_star_mask",
    "hybrid_structure_confidence",
    "texture_coherent_open",
    "texture_layer_for_mode",
    "texture_product_mix",
    "texture_strength_multiplier",
]
