"""Protected broad-veil estimation and Dehaze response."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from ..models import AdvancedParameters
from .arrays import Float32Map
from .filters import box_blur, smooth_step
from .resampling import downsample_average, upsample_bilinear

DEHAZE_SLIDER_GAMMA = 1.28
DEHAZE_AMOUNT = 0.60
DEHAZE_VEIL_RADIUS = 120
DEHAZE_MAX_REDUCTION = 0.11
DEHAZE_CONTRAST_RESTORE = 0.42
DEHAZE_BROAD_CONTRAST_RESTORE = 0.18
DEHAZE_COLOR_RESTORE = 0.20
DEHAZE_HIGHLIGHT_START = 0.84
DEHAZE_HIGHLIGHT_END = 0.99
DEHAZE_NO_LIFT_START = 0.48
DEHAZE_NO_LIFT_END = 0.78
DEHAZE_HIGHLIGHT_GUARD = 0.88
DEHAZE_MIN_POSITIVE_KEEP = 0.04
DEHAZE_NEGATIVE_HAZE_MIX = 0.54
DEHAZE_NEGATIVE_HAZE_LIFT = 0.30
DEHAZE_NEGATIVE_CHROMA_VEIL = 0.18


@dataclass(frozen=True)
class DehazeFields:
    veil: Float32Map
    confidence: Float32Map
    veil_excess: Float32Map
    compact_allowed: Float32Map
    highlight_allowed: Float32Map


def dehaze_strength(slider_value: float) -> float:
    value = min(1.25, max(-1.25, float(slider_value) / 100.0))
    return (1.0 if value >= 0 else -1.0) * abs(value) ** DEHAZE_SLIDER_GAMMA


def build_veil_fields(
    luminance: ArrayLike,
    local_floor: ArrayLike,
    advanced: AdvancedParameters,
    *,
    star_allowed: ArrayLike | None = None,
    full_resolution: bool = False,
) -> DehazeFields:
    """Match the protected veil cache used by preview and final rendering."""

    source = np.asarray(luminance, dtype=np.float32)
    floor = np.asarray(local_floor, dtype=np.float32)
    if source.shape != floor.shape or source.ndim != 2:
        raise ValueError("veil inputs must be matching two-dimensional maps")
    stars = (
        np.ones_like(source)
        if star_allowed is None
        else np.asarray(star_allowed, dtype=np.float32)
    )
    if stars.shape != source.shape:
        raise ValueError("star_allowed must match luminance shape")
    highlight_factor = advanced.factor("dehaze_highlight_protect")
    compact_factor = advanced.factor("dehaze_compact_protect")
    highlight_t = np.asarray(
        smooth_step(DEHAZE_HIGHLIGHT_START, DEHAZE_HIGHLIGHT_END, source),
        dtype=np.float32,
    )
    highlight_protect = np.clip(highlight_t * highlight_factor, 0.0, 1.0)
    compact_protect = np.maximum((1.0 - stars) * compact_factor, highlight_protect)
    compact_allowed = np.clip(1.0 - compact_protect, 0.0, 1.0).astype(np.float32)
    highlight_allowed = np.clip(1.0 - highlight_protect, 0.0, 1.0).astype(np.float32)
    floor_t = np.asarray(smooth_step(0.05, 0.35, floor), dtype=np.float32)
    replacement = np.minimum(source, floor + 0.10 + 0.15 * floor_t)
    cleaned = source * (1.0 - compact_protect) + replacement * compact_protect
    factor = 10 if full_resolution and max(source.shape) > 2200 else 3
    small, actual_factor = downsample_average(cleaned, factor)
    radius = max(
        2,
        round(
            DEHAZE_VEIL_RADIUS
            * advanced.factor("dehaze_veil_size")
            / max(1, actual_factor)
        ),
    )
    small_blur = small
    for _ in range(2):
        small_blur = box_blur(small_blur, radius)
    veil = upsample_bilinear(small_blur, source.shape[1], source.shape[0])
    excess = np.maximum(0.0, veil - floor)
    excess = box_blur(excess, 5)
    low = 0.010 * advanced.factor("dehaze_veil_confidence")
    high = 0.180 * advanced.factor("dehaze_veil_confidence")
    confidence = 0.35 + 0.65 * np.asarray(
        smooth_step(low, high, excess), dtype=np.float32
    )
    confidence = box_blur(confidence, max(2, round(5 * 0.8))).astype(np.float32)
    return DehazeFields(
        veil=veil.astype(np.float32),
        confidence=np.clip(confidence, 0.0, 1.0),
        veil_excess=excess.astype(np.float32),
        compact_allowed=compact_allowed,
        highlight_allowed=highlight_allowed,
    )


def compute_dehaze_delta(
    luminance: ArrayLike,
    fields: DehazeFields,
    slider_value: float,
    advanced: AdvancedParameters,
    *,
    star_allowed: ArrayLike | None = None,
    background_allowed: ArrayLike | None = None,
    protect_sky: bool = True,
    mode: str = "dehaze_protected_tone_color",
) -> Float32Map:
    """Compute the protected luminance response for one Dehaze slider."""

    source = np.asarray(luminance, dtype=np.float32)
    strength = dehaze_strength(slider_value)
    positive = max(0.0, strength)
    if strength == 0:
        return np.zeros_like(source)
    background = (
        np.ones_like(source)
        if background_allowed is None
        else np.asarray(background_allowed, dtype=np.float32)
    )
    veil_strength = advanced.factor("dehaze_veil_strength")
    confidence_factor = advanced.factor("dehaze_veil_confidence")
    highlight_factor = advanced.factor("dehaze_highlight_protect")
    delta = np.zeros_like(source)
    if positive:
        broad_detail = source - fields.veil
        mid_contrast = (
            DEHAZE_BROAD_CONTRAST_RESTORE * positive * veil_strength * broad_detail
        )
        black_t = np.asarray(smooth_step(0.20, 0.68, source), dtype=np.float32)
        black_set = (
            -DEHAZE_MAX_REDUCTION
            * positive
            * veil_strength
            * (0.12 + 0.58 * fields.veil)
            * (1.0 - black_t)
        )
        contrast_restore = (
            DEHAZE_CONTRAST_RESTORE * positive * veil_strength * broad_detail
        )
        highlight = np.asarray(smooth_step(0.78, 0.995, source), dtype=np.float32)
        highlight_shoulder = (
            -0.13 * positive * highlight * np.maximum(0.0, source - 0.78)
        )
        if confidence_factor != 1:
            gate = (
                np.clip(fields.confidence, 0.0, 1.0) ** confidence_factor
                if confidence_factor > 1
                else 1.0
                - (1.0 - np.clip(fields.confidence, 0.0, 1.0))
                ** (1.0 / max(0.5, confidence_factor))
            )
            black_set *= gate
            contrast_restore *= gate
            highlight_shoulder *= gate
        high_strength_taper = 1.0 - 0.34 * float(smooth_step(0.72, 1.0, positive))
        detail_keep = 0.42 + 0.58 * (
            1.0 - np.asarray(smooth_step(0.58, 0.92, source), dtype=np.float32)
        )
        mid_contrast *= high_strength_taper * detail_keep
        contrast_restore *= high_strength_taper * detail_keep
        highlight_shoulder *= high_strength_taper
        no_lift_keep = 1.0 - np.asarray(
            smooth_step(DEHAZE_NO_LIFT_START, DEHAZE_NO_LIFT_END, source),
            dtype=np.float32,
        )
        high_tone = np.asarray(smooth_step(0.70, 0.96, source), dtype=np.float32)
        broad_high_keep = (
            np.minimum(
                no_lift_keep,
                1.0 - DEHAZE_HIGHLIGHT_GUARD * highlight_factor * high_tone,
            )
            if protect_sky
            else np.ones_like(source)
        )
        positive_tone_keep = np.maximum(
            DEHAZE_MIN_POSITIVE_KEEP,
            np.minimum.reduce(
                (fields.highlight_allowed, fields.compact_allowed, broad_high_keep)
            ),
        )
        mid_contrast *= positive_tone_keep
        contrast_restore *= positive_tone_keep
        delta = mid_contrast + black_set + contrast_restore + highlight_shoulder
        if mode != "dehaze_current_ace":
            veil_weight = (
                0.65 + 0.45 * np.clip(background, 0.0, 1.0) if protect_sky else 1.10
            )
            app_veil = -0.105 * positive * veil_weight * np.clip(fields.veil, 0.0, 1.0)
            app_broad = (
                0.22 * positive * broad_detail * high_strength_taper * detail_keep
            )
            if mode == "dehaze_current_gain_match":
                delta *= 2.25
            elif mode == "dehaze_tone_redistribution":
                delta = delta * 1.35 + app_veil + app_broad
            elif mode == "dehaze_color_separation":
                delta *= 1.20
            else:
                delta = delta * 1.35 + app_veil + app_broad
        if protect_sky:
            delta *= no_lift_keep
    else:
        # Negative Dehaze's visible fog is a color/tone blend. Its luminance is
        # intentionally left to the engine's fog reconstruction path.
        delta.fill(0.0)
    return delta.astype(np.float32)


def apply_negative_haze(
    rgb: ArrayLike,
    luminance: ArrayLike,
    slider_value: float,
    advanced: AdvancedParameters,
) -> np.ndarray:
    """Blend the broad warm/blue haze used for negative Dehaze."""

    source = np.asarray(rgb, dtype=np.float32)
    luma = np.asarray(luminance, dtype=np.float32)
    negative = max(0.0, -dehaze_strength(slider_value))
    if negative == 0:
        return np.array(source, copy=True)
    add_back = advanced.factor("dehaze_haze_add_back")
    shape = 0.74 + 0.26 * (
        1.0 - np.asarray(smooth_step(0.70, 0.98, luma), dtype=np.float32)
    )
    mix = DEHAZE_NEGATIVE_HAZE_MIX * negative * add_back * shape
    fog_luminance = np.minimum(
        0.82,
        luma
        + (DEHAZE_NEGATIVE_HAZE_LIFT + 0.10 * (1.0 - luma))
        * negative
        * add_back
        * (1.0 - np.asarray(smooth_step(0.58, 0.98, luma), dtype=np.float32)),
    )
    fog = np.stack(
        (
            fog_luminance * 0.93 + 0.045,
            fog_luminance * 0.99 + 0.055,
            fog_luminance * 1.08 + 0.070,
        ),
        axis=-1,
    )
    output = source * (1.0 - mix[..., None]) + fog * mix[..., None]
    chroma = DEHAZE_NEGATIVE_CHROMA_VEIL * negative * add_back
    fog_luma = np.tensordot(
        output, np.asarray((0.2126, 0.7152, 0.0722)), axes=([-1], [0])
    )
    output = fog_luma[..., None] + (output - fog_luma[..., None]) * (1.0 - chroma)
    return np.clip(output, 0.0, 1.0).astype(np.float32)


__all__ = [
    "DEHAZE_AMOUNT",
    "DehazeFields",
    "apply_negative_haze",
    "build_veil_fields",
    "compute_dehaze_delta",
    "dehaze_strength",
]
